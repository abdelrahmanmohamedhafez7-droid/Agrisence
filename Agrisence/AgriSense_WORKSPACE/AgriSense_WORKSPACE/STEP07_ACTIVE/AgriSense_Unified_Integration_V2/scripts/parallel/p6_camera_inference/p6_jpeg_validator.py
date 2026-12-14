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

import ctypes
import hashlib
import io
import json
import os
import platform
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


def _ldd_libjpeg(imaging_extension: str) -> Optional[str]:
    """Resolve the libjpeg dynamic dependency of the Pillow imaging extension."""
    try:
        proc = subprocess.run(
            ["ldd", imaging_extension], capture_output=True, text=True, timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    for line in proc.stdout.splitlines():
        if "libjpeg" not in line or "=>" not in line:
            continue
        candidate = line.split("=>", 1)[1].strip().split(" (", 1)[0].strip()
        if candidate and os.path.isfile(candidate):
            return candidate
    return None


def _proc_maps_libjpeg_paths() -> list:
    """Return every distinct libjpeg shared object currently mapped in-process."""
    found: list = []
    try:
        with open("/proc/self/maps", "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                parts = line.rstrip("\n").split(None, 5)
                if len(parts) < 6:
                    continue
                path = parts[5]
                if "libjpeg" in os.path.basename(path) and os.path.isfile(path):
                    resolved = str(Path(path).resolve())
                    if resolved not in found:
                        found.append(resolved)
    except OSError:
        return []
    return found


def _bundled_libjpeg_path() -> Dict[str, object]:
    """Locate the libjpeg shared object used by the approved Pillow wheel.

    Preference order (P6-R07 + Directive 04 A2):
    1. the libjpeg dynamic dependency of `PIL._imaging` (resolved with ldd) —
       the exact library Pillow's decoder calls; it must live in the approved
       wheel's own `pillow.libs/`. Other packages loaded into the same process
       (e.g. torchvision maps its own `libjpeg.so.8`) are NOT the approved
       decoder and are never selected; a `PIL._imaging` dependency outside
       `pillow.libs` is refused (fail closed);
    2. the wheel's own bundled `pillow.libs/libjpeg-*.so*` glob;
    3. any mapped libjpeg object ONLY when its realpath is already inside
       `pillow.libs` (defence in depth).

    Returns {"path": str|None, "source": str, "detail": str}.
    """
    detail = ""
    try:
        import PIL
        from PIL import features

        features.check("jpg")
        pillow_libs = (Path(PIL.__file__).resolve().parent.parent / "pillow.libs").resolve()
    except Exception as exc:
        return {"path": None, "source": "unavailable", "detail": f"{type(exc).__name__}: {exc}"}
    imaging_extension = None
    try:
        import PIL._imaging as _imaging  # type: ignore[import-not-found]

        imaging_extension = getattr(_imaging, "__file__", None)
    except Exception as exc:  # pragma: no cover - environment-level failure
        detail = f"PIL._imaging unavailable: {type(exc).__name__}: {exc}"
    if imaging_extension:
        ldd_path = _ldd_libjpeg(imaging_extension)
        if ldd_path:
            resolved = Path(ldd_path).resolve()
            if resolved.is_relative_to(pillow_libs):
                return {
                    "path": str(resolved),
                    "source": "pillow_libs_bundled",
                    "detail": "resolved as the PIL._imaging dynamic dependency",
                }
            return {
                "path": None,
                "source": "foreign_dependency",
                "detail": f"PIL._imaging links libjpeg outside pillow.libs: {resolved}",
            }
        detail = f"{detail}; ldd resolved no libjpeg for PIL._imaging"
    try:
        candidates = sorted(pillow_libs.glob("libjpeg-*.so*"))
        if candidates:
            return {
                "path": str(candidates[0]),
                "source": "pillow_libs_bundled",
                "detail": detail,
            }
    except Exception as exc:  # pragma: no cover - environment-level failure
        detail = f"{detail}; {type(exc).__name__}: {exc}"
    for mapped in _proc_maps_libjpeg_paths():
        try:
            if Path(mapped).is_relative_to(pillow_libs):
                return {"path": mapped, "source": "proc_self_maps", "detail": detail}
        except ValueError:  # pragma: no cover
            continue
    return {
        "path": None,
        "source": "unavailable",
        "detail": (
            f"{detail}; no approved bundled libjpeg located "
            f"(mapped: {_proc_maps_libjpeg_paths()})"
        ),
    }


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
    status: str  # "OK" | "WARNING" | "FAILED" | "UNAVAILABLE" | "ABI_UNVERIFIED"
    warnings: int = 0
    detail: str = ""
    library: str = ""
    library_source: str = ""
    abi: Dict[str, object] = field(default_factory=dict)


def _jpg_api_numeric(api_version: Optional[str]) -> Optional[int]:
    """"6.2" -> 62 (JPEG_LIB_VERSION encoding used by libjpeg's jconfig.h)."""
    if not isinstance(api_version, str):
        return None
    parts = api_version.strip().split(".")
    if len(parts) < 2:
        return None
    try:
        return int(parts[0]) * 10 + int(parts[1])
    except ValueError:
        return None


def native_abi_binding(lib_path: Optional[str] = None) -> Dict[str, object]:
    """Bind the selected libjpeg to the approved Pillow installation + native ABI.

    Directive 04 (CP02 residual A2): locating a mapped library named "libjpeg"
    does NOT prove ABI compatibility or that it belongs to the approved Pillow
    installation. This records OS/architecture/endianness/pointer+long sizes,
    the actual library identity (SHA-256, size), the libjpeg-turbo version and
    JPEG API version reported by Pillow's own build, the ldd-resolved dynamic
    dependency of `PIL._imaging`, and whether the selected object is the
    approved Pillow wheel's bundled library. `abi_ok` is True only when every
    binding agrees; otherwise the strict probe fails closed.

    The fixed native struct layout itself is verified inside the isolated
    child (`p6_jpeg_strict_probe.py`, ABI profile per libjpeg-turbo version).
    """
    record: Dict[str, object] = {
        "platform": {
            "system": platform.system(),
            "machine": platform.machine(),
            "byteorder": sys.byteorder,
            "pointer_bits": ctypes.sizeof(ctypes.c_void_p) * 8,
            "long_bits": ctypes.sizeof(ctypes.c_long) * 8,
        },
        "library_path": None,
        "library_realpath": None,
        "library_sha256": None,
        "library_bytes": None,
        "library_source": "",
        "pillow_libs_dir": None,
        "bundled_with_approved_pillow": False,
        "imaging_extension": None,
        "ldd_imaging_libjpeg": None,
        "proc_maps_libjpeg": None,
        "jpeg_api_version": None,
        "jpeg_lib_version": None,
        "libjpeg_turbo_version": None,
        "expectations": None,
        "abi_ok": False,
        "abi_error": "",
    }
    if lib_path is None:
        found = _bundled_libjpeg_path()
        lib_path = found.get("path")
        record["library_source"] = str(found.get("source", ""))
    if not lib_path or not os.path.isfile(lib_path):
        record["abi_error"] = "no bundled libjpeg object located"
        return record
    record["library_path"] = str(lib_path)
    try:
        record["library_realpath"] = str(Path(lib_path).resolve())
        record["library_bytes"] = os.path.getsize(lib_path)
        h = hashlib.sha256()
        with open(lib_path, "rb") as fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                h.update(block)
        record["library_sha256"] = h.hexdigest()
    except OSError as exc:
        record["abi_error"] = f"cannot read library identity: {exc}"
        return record

    try:
        import PIL
        from PIL import features

        pillow_libs = (Path(PIL.__file__).resolve().parent.parent / "pillow.libs").resolve()
        record["pillow_libs_dir"] = str(pillow_libs)
        record["jpeg_api_version"] = features.version("jpg")
        if features.check_feature("libjpeg_turbo"):
            record["libjpeg_turbo_version"] = features.version("libjpeg_turbo")
        import PIL._imaging as _imaging  # type: ignore[import-not-found]

        imaging_extension = getattr(_imaging, "__file__", None)
        record["imaging_extension"] = imaging_extension
    except Exception as exc:  # pragma: no cover - environment-level failure
        record["abi_error"] = f"Pillow binding unavailable: {type(exc).__name__}: {exc}"
        return record

    jpeg_lib_version = _jpg_api_numeric(record.get("jpeg_api_version"))
    record["jpeg_lib_version"] = jpeg_lib_version
    if jpeg_lib_version is None:
        record["abi_error"] = f"unrecognized JPEG API version {record.get('jpeg_api_version')!r}"
        return record
    if not record.get("libjpeg_turbo_version"):
        record["abi_error"] = "Pillow reports no libjpeg-turbo build identity"
        return record

    selected_real = Path(str(record["library_realpath"]))
    try:
        bundled = selected_real.is_relative_to(pillow_libs)
    except ValueError:  # pragma: no cover - py<3.9 fallback
        bundled = str(selected_real).startswith(str(pillow_libs) + os.sep)
    record["bundled_with_approved_pillow"] = bool(bundled)

    ldd_path = _ldd_libjpeg(imaging_extension) if imaging_extension else None
    record["ldd_imaging_libjpeg"] = str(Path(ldd_path).resolve()) if ldd_path else None
    mapped_paths = _proc_maps_libjpeg_paths()
    record["proc_maps_libjpeg"] = str(selected_real) if str(selected_real) in mapped_paths else None
    record["proc_maps_libjpeg_objects"] = [os.path.basename(p) for p in mapped_paths]

    if not bundled:
        record["abi_error"] = (
            "selected libjpeg is not the approved Pillow wheel's bundled library "
            f"({selected_real} outside {pillow_libs})"
        )
        return record
    if record["ldd_imaging_libjpeg"] is not None and record["ldd_imaging_libjpeg"] != str(selected_real):
        record["abi_error"] = (
            "selected libjpeg differs from the dynamic dependency resolved for PIL._imaging"
        )
        return record
    if mapped_paths and str(selected_real) not in mapped_paths:
        record["abi_error"] = (
            "selected libjpeg is not among the libjpeg objects actually mapped in this process"
        )
        return record

    record["expectations"] = {
        "library_sha256": record["library_sha256"],
        "libjpeg_turbo_version": record["libjpeg_turbo_version"],
        "jpeg_lib_version": jpeg_lib_version,
    }
    record["abi_ok"] = True
    return record


def strict_native_warning_probe(raw: bytes) -> StrictProbeResult:
    """Run the isolated strict native warning probe (P6-R07 + D04 ABI binding).

    Fail-closed: if native identity/ABI cannot be bound to the approved Pillow
    installation (Directive 04 A2), if the probe cannot run (no bundled libjpeg,
    no child script, timeout, crash, malformed child output, non-zero exit) or
    if the child reports ABI/version mismatch, the payload is rejected.
    """
    lib = _bundled_libjpeg_path()
    lib_path = lib.get("path")
    if not lib_path:
        return StrictProbeResult(
            available=False, status="UNAVAILABLE",
            detail=f"bundled libjpeg not found ({lib.get('detail', '')})",
        )
    source = str(lib.get("source", ""))
    binding = native_abi_binding(str(lib_path))
    if not binding.get("abi_ok"):
        return StrictProbeResult(
            available=False, status="ABI_UNVERIFIED",
            detail=f"native ABI binding failed: {binding.get('abi_error', 'unknown')}",
            library=str(lib_path), library_source=source, abi=binding,
        )
    script = _strict_probe_script_path()
    if script is None:
        return StrictProbeResult(
            available=False, status="UNAVAILABLE",
            detail="strict probe child script not found",
            library=str(lib_path), library_source=source, abi=binding,
        )
    expectations = json.dumps(binding.get("expectations") or {}, sort_keys=True)
    try:
        proc = subprocess.run(
            [sys.executable, "-I", str(script), str(lib_path), expectations],
            input=bytes(raw),
            capture_output=True,
            timeout=_STRICT_PROBE_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as exc:
        return StrictProbeResult(
            available=False, status="FAILED", detail=f"probe timeout: {exc}",
            library=str(lib_path), library_source=source, abi=binding,
        )
    except OSError as exc:
        return StrictProbeResult(
            available=False, status="FAILED", detail=f"probe spawn failed: {exc}",
            library=str(lib_path), library_source=source, abi=binding,
        )
    stderr_tail = (proc.stderr or b"").decode("utf-8", errors="replace").strip()[-300:]
    if proc.returncode == 96:
        return StrictProbeResult(
            available=False, status="ABI_UNVERIFIED",
            detail=f"libjpeg reported an ABI/version mismatch: {stderr_tail}",
            library=str(lib_path), library_source=source, abi=binding,
        )
    if proc.returncode != 0:
        return StrictProbeResult(
            available=True, status="FAILED",
            detail=f"libjpeg fatal error in probe (exit {proc.returncode}): {stderr_tail}",
            library=str(lib_path), library_source=source, abi=binding,
        )
    try:
        line = (proc.stdout or b"").decode("utf-8", errors="replace").strip().splitlines()[-1]
        doc = json.loads(line)
    except (ValueError, IndexError) as exc:
        return StrictProbeResult(
            available=True, status="FAILED",
            detail=f"malformed probe output: {exc}",
            library=str(lib_path), library_source=source, abi=binding,
        )
    status = str(doc.get("status", "FAILED"))
    if status == "ABI_UNVERIFIED":
        return StrictProbeResult(
            available=False, status="ABI_UNVERIFIED",
            detail=str(doc.get("detail", "child rejected the native ABI identity")),
            library=str(lib_path), library_source=source, abi=binding,
        )
    if status == "FAILED":
        return StrictProbeResult(
            available=True, status="FAILED",
            detail=str(doc.get("detail", "probe reported failure")),
            library=str(lib_path), library_source=source, abi=binding,
        )
    warnings_count = doc.get("warnings", 0)
    if not isinstance(warnings_count, int) or warnings_count < 0:
        return StrictProbeResult(
            available=True, status="FAILED", detail="probe warnings count malformed",
            library=str(lib_path), library_source=source, abi=binding,
        )
    detail = stderr_tail if warnings_count > 0 else ""
    return StrictProbeResult(
        available=True, status=str(status), warnings=int(warnings_count), detail=detail,
        library=str(lib_path), library_source=source, abi=binding,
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
        "abi": probe.abi,
    }
    if probe.status == "ABI_UNVERIFIED":
        return _reject(
            "STRICT_PROBE_ABI_UNVERIFIED",
            f"strict native probe ABI unverified: {probe.detail}",
            byte_length=len(raw),
            bytes_sha256=digest,
            detected_format="JPEG",
            width=width,
            height=height,
            pixel_count=pixel_count,
            decoder=identity,
            strict_probe=probe_record,
        )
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
