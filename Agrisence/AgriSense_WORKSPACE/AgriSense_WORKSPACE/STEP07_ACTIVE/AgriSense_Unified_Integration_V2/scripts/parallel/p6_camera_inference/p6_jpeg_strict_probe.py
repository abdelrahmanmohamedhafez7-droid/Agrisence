"""P6 CP02-CORRECTIVE (P6-R07) — isolated strict native JPEG warning probe.

Run as a child process by `p6_jpeg_validator`. The child reads one JPEG byte
payload from stdin, decodes it with the approved Pillow 13.0.0 wheel's OWN
bundled libjpeg-turbo through the C API (`ctypes`), and prints one JSON line
reporting the native error manager's `num_warnings` and decode outcome.

WHY THIS EXISTS
---------------
Pillow 13.0.0's `src/libImaging/JpegDecode.c` discards libjpeg warnings (its
`/* if (jerr.pub.num_warnings) return BROKEN; */` line is commented out), so a
stream truncated mid-scan with a syntactically valid EOI re-appended decodes
"successfully" with silent gray pixel fill and no Python-visible warning.
libjpeg itself still counts the warning. This probe reads `num_warnings`
directly from the native `jpeg_error_mgr`, closing that documented OPEN
decoder boundary WITHOUT adding any dependency: the shared library is part of
the already-approved, already-installed Pillow wheel.

ISOLATION
---------
This is a separate process started with `python -I`. `error_exit` is replaced
by a callback that terminates the child with exit code 97, so a corrupt or
hostile stream can never longjmp into Python or disturb the parent process.
The parent treats any non-zero child exit as a strict-probe failure
(fail-closed).

STRUCT LAYOUT PROVENANCE
------------------------
Field offsets below were verified against libjpeg-turbo 3.2.0 headers
(`jpeglib.h`, `jerror.h`, `jmorecfg.h`, and a minimal `jconfig.h` with
`JPEG_LIB_VERSION=62`, `BITS_IN_JSAMPLE=8`), the exact source of the library
bundled in the approved Pillow 13.0.0 wheel
(`pillow.libs/libjpeg-*.so.62.4.0`): sizeof(jpeg_decompress_struct)=632,
sizeof(jpeg_error_mgr)=168.

Protocol
--------
argv[1] : absolute path to the bundled libjpeg shared object
argv[2] : optional JSON expectations (parent-verified library SHA-256, Pillow
          libjpeg-turbo build version and ABI profile); verified before any
          decode. A mismatch yields {"status": "ABI_UNVERIFIED"}.
stdin   : raw JPEG bytes
stdout  : one JSON object
            {"status": "OK"|"WARNING"|"FAILED", "warnings": int,
             "width": int, "height": int, "components": int, "rows": int,
             "detail": str}
stderr  : libjpeg's own warning text (diagnostic only)
exit 0  : JSON written; exit 97: libjpeg fatal error (error_exit callback)
"""

from __future__ import annotations

import ctypes
import hashlib
import json
import os
import platform
import re
import struct
import sys

CINFO_SIZE = 632          # sizeof(struct jpeg_decompress_struct), turbo 3.2.0
ERR_SIZE = 1024           # >= sizeof(struct jpeg_error_mgr) (168), padded
OFF_ERR_EXIT = 0          # jpeg_error_mgr.error_exit (function pointer)
OFF_MSG_CODE = 40         # jpeg_error_mgr.msg_code (int)
OFF_NUM_WARNINGS = 128    # jpeg_error_mgr.num_warnings (long)
OFF_OUT_WIDTH = 136       # jpeg_decompress_struct.output_width (JDIMENSION/u32)
OFF_OUT_HEIGHT = 140      # jpeg_decompress_struct.output_height (u32)
OFF_OUT_COMPONENTS = 148  # jpeg_decompress_struct.output_components (int)
JPEG_LIB_VERSION = 62     # from the wheel-bundled library (jconfig.h)
MAX_CHILD_BYTES = 32 * 1024 * 1024
MAX_CHILD_PIXELS = 50_000_000

#: Platform expectations for the pinned native ABI (Directive 04 / CP02 residual
#: A2). The fixed struct layout below is only valid for this exact tuple; any
#: other platform fails closed (`ABI_UNVERIFIED`) instead of guessing.
EXPECTED_PLATFORM = {
    "system": "Linux",
    "machine": "x86_64",
    "byteorder": "little",
    "pointer_bits": 64,
    "long_bits": 64,
}

#: Known-good layout profiles, keyed by (libjpeg-turbo version, JPEG_LIB_VERSION).
#: Values were derived from the pinned libjpeg-turbo 3.2.0 headers
#: (jpeglib.h/jerror.h/jmorecfg.h + minimal jconfig.h) and are enforced, never
#: assumed: a library whose embedded version or required struct size does not
#: match is rejected before any decode (`jpeg_CreateDecompress` also checks the
#: exact SIZEOF(struct jpeg_decompress_struct) and JPEG_LIB_VERSION itself and
#: calls error_exit on mismatch, which this child turns into a hard failure).
ABI_PROFILES = {
    ("3.2.0", 62): {
        "sizeof_jpeg_decompress_struct": CINFO_SIZE,
        "sizeof_jpeg_error_mgr": 168,
        "offsetof_error_exit": OFF_ERR_EXIT,
        "offsetof_msg_code": OFF_MSG_CODE,
        "offsetof_num_warnings": OFF_NUM_WARNINGS,
        "offsetof_output_width": OFF_OUT_WIDTH,
        "offsetof_output_height": OFF_OUT_HEIGHT,
        "offsetof_output_components": OFF_OUT_COMPONENTS,
    },
}

#: libjpeg error codes that mean "ABI/version mismatch" (jerror.h):
#: JERR_BAD_LIB_VERSION = 12, JERR_BAD_STRUCT_SIZE = 21.
ABI_MISMATCH_ERROR_CODES = (12, 21)

_VERSION_PATTERN = re.compile(rb"libjpeg-turbo version ([0-9]+\.[0-9]+\.[0-9]+)")


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _embedded_turbo_version(path: str) -> str:
    """Read the libjpeg-turbo version string embedded in the shared object."""
    with open(path, "rb") as fh:
        data = fh.read()
    m = _VERSION_PATTERN.search(data)
    return m.group(1).decode("ascii") if m else ""


def _platform_ok() -> tuple[bool, str]:
    actual = {
        "system": platform.system(),
        "machine": platform.machine(),
        "byteorder": sys.byteorder,
        "pointer_bits": ctypes.sizeof(ctypes.c_void_p) * 8,
        "long_bits": ctypes.sizeof(ctypes.c_long) * 8,
    }
    if actual != EXPECTED_PLATFORM:
        return False, f"platform {actual} != expected {EXPECTED_PLATFORM}"
    return True, ""


def _verify_abi_binding(lib_path: str, expected: dict | None) -> tuple[bool, dict, str]:
    """Verify native identity + ABI profile before touching the struct layout."""
    info = {
        "platform": {
            "system": platform.system(),
            "machine": platform.machine(),
            "byteorder": sys.byteorder,
            "pointer_bits": ctypes.sizeof(ctypes.c_void_p) * 8,
            "long_bits": ctypes.sizeof(ctypes.c_long) * 8,
        },
        "library_sha256": "",
        "library_bytes": 0,
        "embedded_turbo_version": "",
        "jpeg_lib_version": JPEG_LIB_VERSION,
        "profile": None,
    }
    ok, why = _platform_ok()
    if not ok:
        return False, info, f"platform mismatch: {why}"
    try:
        info["library_sha256"] = _sha256_file(lib_path)
        info["library_bytes"] = os.path.getsize(lib_path)
        info["embedded_turbo_version"] = _embedded_turbo_version(lib_path)
    except OSError as exc:
        return False, info, f"cannot read library identity: {exc}"
    profile = ABI_PROFILES.get((info["embedded_turbo_version"], JPEG_LIB_VERSION))
    if profile is None:
        return False, info, (
            "no known ABI profile for libjpeg-turbo "
            f"{info['embedded_turbo_version']!r} / JPEG_LIB_VERSION {JPEG_LIB_VERSION}"
        )
    info["profile"] = profile
    if expected:
        # Parent-supplied expectations (from the validator's Pillow-bound check).
        if expected.get("library_sha256") and expected["library_sha256"] != info["library_sha256"]:
            return False, info, "library SHA-256 differs from the parent-verified library"
        if expected.get("libjpeg_turbo_version") and expected["libjpeg_turbo_version"] != info["embedded_turbo_version"]:
            return False, info, "embedded libjpeg-turbo version differs from Pillow's build identity"
        if expected.get("jpeg_lib_version") not in (None, JPEG_LIB_VERSION):
            return False, info, "JPEG_LIB_VERSION differs from the expected ABI version"
        exp_profile = expected.get("profile")
        if exp_profile and exp_profile != profile:
            return False, info, "struct layout profile differs from the expected ABI profile"
    return True, info, ""


def _emit(doc: dict) -> None:
    sys.stdout.write(json.dumps(doc) + "\n")
    sys.stdout.flush()


def main(argv) -> int:
    if len(argv) < 2:
        _emit({"status": "FAILED", "detail": "usage: p6_jpeg_strict_probe.py LIBJPEG [EXPECTATIONS_JSON] [abi-only]"})
        return 2
    lib_path = argv[1]
    expected = None
    if len(argv) >= 3 and argv[2]:
        try:
            expected = json.loads(argv[2])
        except ValueError as exc:
            _emit({"status": "ABI_UNVERIFIED", "detail": f"malformed expectations json: {exc}"})
            return 0
        if not isinstance(expected, dict):
            _emit({"status": "ABI_UNVERIFIED", "detail": "expectations json must be an object"})
            return 0
    abi_only = len(argv) >= 4 and argv[3] == "abi-only"
    if abi_only:
        abi_ok, abi_info, abi_detail = _verify_abi_binding(lib_path, expected)
        _emit({
            "status": "ABI_OK" if abi_ok else "ABI_UNVERIFIED",
            "detail": abi_detail,
            "abi": abi_info,
        })
        return 0
    data = sys.stdin.buffer.read(MAX_CHILD_BYTES + 1)
    if len(data) > MAX_CHILD_BYTES:
        _emit({"status": "FAILED", "detail": "input exceeds child byte guard"})
        return 2

    # ABI binding (Directive 04 / CP02 residual A2): platform, library identity,
    # embedded libjpeg-turbo version and struct-layout profile MUST be verified
    # before the fixed offsets are used. Unknown/incompatible -> fail closed.
    abi_ok, abi_info, abi_detail = _verify_abi_binding(lib_path, expected)
    if not abi_ok:
        _emit({"status": "ABI_UNVERIFIED", "detail": abi_detail, "abi": abi_info})
        return 0
    if len(data) < 4:
        _emit({"status": "FAILED", "detail": "input too short for JPEG", "abi": abi_info})
        return 0

    try:
        lib = ctypes.CDLL(lib_path)
    except OSError as exc:
        _emit({"status": "ABI_UNVERIFIED", "detail": f"cannot load libjpeg: {exc}", "abi": abi_info})
        return 2

    lib.jpeg_std_error.restype = ctypes.c_void_p
    lib.jpeg_std_error.argtypes = [ctypes.c_void_p]
    lib.jpeg_CreateDecompress.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_size_t]
    lib.jpeg_mem_src.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
    lib.jpeg_read_header.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.jpeg_read_header.restype = ctypes.c_int
    lib.jpeg_start_decompress.argtypes = [ctypes.c_void_p]
    lib.jpeg_start_decompress.restype = ctypes.c_int
    lib.jpeg_read_scanlines.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.c_uint
    ]
    lib.jpeg_read_scanlines.restype = ctypes.c_uint
    lib.jpeg_finish_decompress.argtypes = [ctypes.c_void_p]
    lib.jpeg_finish_decompress.restype = ctypes.c_int
    lib.jpeg_destroy_decompress.argtypes = [ctypes.c_void_p]

    errbuf = ctypes.create_string_buffer(ERR_SIZE)
    cinfo = ctypes.create_string_buffer(CINFO_SIZE)
    err_addr = lib.jpeg_std_error(ctypes.addressof(errbuf))
    if err_addr != ctypes.addressof(errbuf):
        _emit({"status": "FAILED", "detail": "jpeg_std_error returned unexpected pointer"})
        return 2

    exit_type = ctypes.CFUNCTYPE(None, ctypes.c_void_p)

    def _on_fatal_error(_cinfo_ptr):
        # Never return into libjpeg: terminate THIS child only. ABI/version
        # mismatch codes use a distinct exit (96) so the parent can report
        # ABI_UNVERIFIED rather than a generic decode failure.
        try:
            code = struct.unpack_from("<i", errbuf.raw, OFF_MSG_CODE)[0]
            os.write(2, ("libjpeg fatal error %d\n" % code).encode())
        finally:
            os._exit(96 if code in ABI_MISMATCH_ERROR_CODES else 97)

    callback = exit_type(_on_fatal_error)
    struct.pack_into("<Q", errbuf, OFF_ERR_EXIT, ctypes.cast(callback, ctypes.c_void_p).value)
    struct.pack_into("<Q", cinfo, 0, err_addr)

    lib.jpeg_CreateDecompress(ctypes.addressof(cinfo), JPEG_LIB_VERSION, CINFO_SIZE)
    buf = ctypes.create_string_buffer(data, len(data))
    lib.jpeg_mem_src(ctypes.addressof(cinfo), ctypes.addressof(buf), len(data))

    header = lib.jpeg_read_header(ctypes.addressof(cinfo), 1)
    if header != 1:
        lib.jpeg_destroy_decompress(ctypes.addressof(cinfo))
        _emit({"status": "FAILED", "stage": "read_header", "detail": f"read_header={header}"})
        return 0

    started = lib.jpeg_start_decompress(ctypes.addressof(cinfo))
    if not started:
        lib.jpeg_destroy_decompress(ctypes.addressof(cinfo))
        _emit({"status": "FAILED", "stage": "start_decompress", "detail": "start_decompress=0"})
        return 0

    out_w = struct.unpack_from("<I", cinfo.raw, OFF_OUT_WIDTH)[0]
    out_h = struct.unpack_from("<I", cinfo.raw, OFF_OUT_HEIGHT)[0]
    out_comp = struct.unpack_from("<i", cinfo.raw, OFF_OUT_COMPONENTS)[0]
    if out_w <= 0 or out_h <= 0 or out_comp <= 0 or out_w * out_h > MAX_CHILD_PIXELS:
        lib.jpeg_destroy_decompress(ctypes.addressof(cinfo))
        _emit({"status": "FAILED", "stage": "dimension_guard",
               "detail": f"unsafe dimensions {out_w}x{out_h}x{out_comp}"})
        return 0

    row = ctypes.create_string_buffer(max(1, out_w * out_comp))
    row_ptr = (ctypes.c_void_p * 1)(ctypes.addressof(row))
    rows_read = 0
    while rows_read < out_h:
        n = lib.jpeg_read_scanlines(ctypes.addressof(cinfo), row_ptr, 1)
        if n == 0:
            break
        rows_read += int(n)
    finished = lib.jpeg_finish_decompress(ctypes.addressof(cinfo))
    warnings = struct.unpack_from("<q", errbuf.raw, OFF_NUM_WARNINGS)[0]
    lib.jpeg_destroy_decompress(ctypes.addressof(cinfo))

    if rows_read != out_h:
        _emit({"status": "FAILED", "stage": "scanlines",
               "detail": f"read {rows_read}/{out_h} rows", "warnings": int(warnings)})
        return 0
    if not finished:
        _emit({"status": "FAILED", "stage": "finish_decompress",
               "detail": "finish_decompress=0", "warnings": int(warnings)})
        return 0
    status = "WARNING" if warnings > 0 else "OK"
    _emit({
        "status": status,
        "warnings": int(warnings),
        "width": int(out_w),
        "height": int(out_h),
        "components": int(out_comp),
        "rows": int(rows_read),
        "abi": abi_info,
    })
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
