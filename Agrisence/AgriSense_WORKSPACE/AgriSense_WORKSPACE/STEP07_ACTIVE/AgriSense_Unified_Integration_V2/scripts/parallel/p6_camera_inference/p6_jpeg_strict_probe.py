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
import json
import os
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


def _emit(doc: dict) -> None:
    sys.stdout.write(json.dumps(doc) + "\n")
    sys.stdout.flush()


def main(argv) -> int:
    if len(argv) < 2:
        _emit({"status": "FAILED", "detail": "usage: p6_jpeg_strict_probe.py LIBJPEG"})
        return 2
    lib_path = argv[1]
    data = sys.stdin.buffer.read(MAX_CHILD_BYTES + 1)
    if len(data) > MAX_CHILD_BYTES:
        _emit({"status": "FAILED", "detail": "input exceeds child byte guard"})
        return 2
    if len(data) < 4:
        _emit({"status": "FAILED", "detail": "input too short for JPEG"})
        return 0

    try:
        lib = ctypes.CDLL(lib_path)
    except OSError as exc:
        _emit({"status": "FAILED", "detail": f"cannot load libjpeg: {exc}"})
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
        # Never return into libjpeg: terminate THIS child only.
        try:
            code = struct.unpack_from("<i", errbuf.raw, OFF_MSG_CODE)[0]
            os.write(2, ("libjpeg fatal error %d\n" % code).encode())
        finally:
            os._exit(97)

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
    })
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
