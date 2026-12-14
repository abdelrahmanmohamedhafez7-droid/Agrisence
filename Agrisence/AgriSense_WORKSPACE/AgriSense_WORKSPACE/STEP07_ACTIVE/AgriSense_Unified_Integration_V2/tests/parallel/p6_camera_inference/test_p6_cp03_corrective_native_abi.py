"""P6 CP03 (Directive 04) — cp02 residual A2: strict JPEG native ABI binding.

The CP02 strict native probe binds ctypes struct offsets derived from
libjpeg-turbo 3.2.0 headers. Directive 04 A2 requires that before a new
consuming runtime is used the probe must verify OS/architecture/endianness,
pointer/long sizes, the actual library identity, the JPEG API version and the
exact libjpeg-turbo version, and that the selected library belongs to the
approved Pillow installation (its own bundled library) — not merely a mapped
object whose filename contains "libjpeg". Unknown or incompatible native
identity fails closed.

Evidence tier: ACTUAL_ISOLATED_IMPLEMENTATION (real Pillow 13.0.0 wheel's own
bundled libjpeg-turbo; isolated `python -I` child process).
"""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import os
import platform
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import p6_cp02_support as SUP  # noqa: E402

JPEG = SUP.JPEG
SCRIPTS = SUP.BACKEND / "scripts" / "parallel" / "p6_camera_inference"
PROBE = SCRIPTS / "p6_jpeg_strict_probe.py"
MALFORMED_SHA256 = "b923a19d905d8b75e5d2ae52847bd28667ff54de8f2e90d6ba23afa80c3c4a61"


def _load_probe_module():
    spec = importlib.util.spec_from_file_location("p6_jpeg_strict_probe_mod", PROBE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _bundled_copy(tmp_path: Path, mutate=None) -> Path:
    """Copy the bundled libjpeg to tmp_path (optionally mutating bytes)."""
    src = JPEG._bundled_libjpeg_path()["path"]
    data = Path(src).read_bytes()
    if mutate is not None:
        data = mutate(data)
    dst = tmp_path / Path(src).name
    dst.write_bytes(data)
    os.chmod(dst, 0o700)
    return dst


def _run_child(lib_path, stdin_bytes: bytes = b"", expectations=None, abi_only=False):
    argv = [sys.executable, "-I", str(PROBE), str(lib_path)]
    if expectations is not None:
        argv.append(json.dumps(expectations))
    if abi_only:
        if expectations is None:
            argv.append("")
        argv.append("abi-only")
    return subprocess.run(argv, input=stdin_bytes, capture_output=True, timeout=60)


# --------------------------------------------------------------------------- #
# Positive binding: the approved wheel's bundled library verifies end-to-end
# --------------------------------------------------------------------------- #
def test_a2_abi_binding_verifies_platform_and_approved_library():
    binding = JPEG.native_abi_binding()
    assert binding["abi_ok"] is True, binding["abi_error"]
    assert binding["platform"] == {
        "system": "Linux",
        "machine": "x86_64",
        "byteorder": "little",
        "pointer_bits": 64,
        "long_bits": 64,
    }
    assert binding["bundled_with_approved_pillow"] is True
    assert binding["library_sha256"] and len(binding["library_sha256"]) == 64
    assert binding["library_bytes"] > 0
    assert binding["jpeg_api_version"] == "6.2"
    assert binding["jpeg_lib_version"] == 62
    assert binding["libjpeg_turbo_version"] == "3.2.0"
    assert binding["pillow_libs_dir"] and "pillow.libs" in binding["pillow_libs_dir"]
    assert binding["ldd_imaging_libjpeg"] == binding["library_realpath"]
    assert binding["expectations"] == {
        "library_sha256": binding["library_sha256"],
        "libjpeg_turbo_version": "3.2.0",
        "jpeg_lib_version": 62,
    }


def test_a2_child_abi_only_mode_reports_ok_and_library_sha():
    binding = JPEG.native_abi_binding()
    proc = _run_child(binding["library_path"], expectations=binding["expectations"], abi_only=True)
    assert proc.returncode == 0, proc.stderr
    doc = json.loads(proc.stdout.decode().strip().splitlines()[-1])
    assert doc["status"] == "ABI_OK"
    assert doc["abi"]["library_sha256"] == binding["library_sha256"]
    assert doc["abi"]["embedded_turbo_version"] == "3.2.0"
    assert doc["abi"]["platform"]["machine"] == "x86_64"


def test_a2_valid_jpeg_still_accepted_with_abi_recorded():
    valid = SUP.generate_valid_jpeg()
    out = JPEG.inspect_jpeg_bytes(valid)
    assert out.accepted is True
    abi = out.strict_probe["abi"]
    assert abi["abi_ok"] is True
    assert abi["bundled_with_approved_pillow"] is True
    assert abi["library_sha256"] == hashlib.sha256(Path(abi["library_path"]).read_bytes()).hexdigest()
    assert out.strict_probe["warnings"] == 0


def test_a2_exact_malformed_reproducer_still_rejected():
    malformed = SUP.generate_malformed_truncated_with_eoi()
    assert len(malformed) == 916
    assert hashlib.sha256(malformed).hexdigest() == MALFORMED_SHA256
    out = JPEG.inspect_jpeg_bytes(malformed)
    assert out.accepted is False
    assert out.reason_code == "JPEG_DECODER_WARNINGS"
    assert out.strict_probe["warnings"] == 1
    assert out.strict_probe["abi"]["abi_ok"] is True


# --------------------------------------------------------------------------- #
# Negative binding: unrelated / non-bundled / mismatched native identity fails
# --------------------------------------------------------------------------- #
def test_a2_non_bundled_copy_of_libjpeg_is_rejected(monkeypatch, tmp_path):
    """A file merely NAMED libjpeg is not the approved Pillow library."""
    copy = _bundled_copy(tmp_path)
    assert copy.name.startswith("libjpeg-")
    monkeypatch.setattr(
        JPEG, "_bundled_libjpeg_path",
        lambda: {"path": str(copy), "source": "proc_self_maps", "detail": ""},
    )
    binding = JPEG.native_abi_binding(str(copy))
    assert binding["abi_ok"] is False
    assert "not the approved Pillow wheel" in binding["abi_error"]
    out = JPEG.inspect_jpeg_bytes(SUP.generate_valid_jpeg())
    assert out.accepted is False
    assert out.reason_code == "STRICT_PROBE_ABI_UNVERIFIED"
    assert out.strict_probe["status"] == "ABI_UNVERIFIED"
    assert out.strict_probe["abi"]["abi_ok"] is False


def test_a2_unrelated_mapped_libjpeg_is_rejected(monkeypatch, tmp_path):
    """A different mapped libjpeg object must not be silently selected."""
    other = _bundled_copy(tmp_path, mutate=lambda d: d + b"\x00")
    real_paths = JPEG._proc_maps_libjpeg_paths
    monkeypatch.setattr(
        JPEG, "_proc_maps_libjpeg_paths",
        lambda: [str(other)] + [p for p in real_paths() if p != str(other)],
    )
    # Simulate the approved library NOT being mapped while another is.
    monkeypatch.setattr(
        JPEG, "_proc_maps_libjpeg_paths",
        lambda: [str(other)],
        raising=True,
    )
    binding = JPEG.native_abi_binding()
    assert binding["abi_ok"] is False
    assert "not among the libjpeg objects actually mapped" in binding["abi_error"]
    out = JPEG.inspect_jpeg_bytes(SUP.generate_valid_jpeg())
    assert out.accepted is False
    assert out.reason_code == "STRICT_PROBE_ABI_UNVERIFIED"


def test_a2_foreign_imaging_dependency_discovery_refused(monkeypatch, tmp_path):
    """If PIL._imaging links a libjpeg outside pillow.libs, discovery refuses."""
    other = _bundled_copy(tmp_path, mutate=lambda d: d + b"\x00")
    monkeypatch.setattr(JPEG, "_ldd_libjpeg", lambda _ext: str(other))
    found = JPEG._bundled_libjpeg_path()
    assert found["path"] is None
    assert found["source"] == "foreign_dependency"
    assert "outside pillow.libs" in found["detail"]
    out = JPEG.inspect_jpeg_bytes(SUP.generate_valid_jpeg())
    assert out.accepted is False
    assert out.reason_code in ("STRICT_NATIVE_PROBE_UNAVAILABLE",)


def test_a2_ldd_dependency_mismatch_is_rejected(monkeypatch, tmp_path):
    bundled_path = JPEG._bundled_libjpeg_path()["path"]
    assert bundled_path
    other = _bundled_copy(tmp_path, mutate=lambda d: d + b"\x00")
    monkeypatch.setattr(JPEG, "_ldd_libjpeg", lambda _ext: str(other))
    # The binding's own ldd check must refuse a mismatch even for an otherwise
    # approved bundled library path.
    binding = JPEG.native_abi_binding(str(bundled_path))
    assert binding["abi_ok"] is False
    assert "dynamic dependency resolved for PIL._imaging" in binding["abi_error"]


def test_a2_unknown_embedded_turbo_version_has_no_abi_profile(tmp_path):
    """An unknown libjpeg-turbo version has no struct-layout profile -> closed."""
    probe_mod = _load_probe_module()
    assert ("3.2.0", 62) in probe_mod.ABI_PROFILES
    assert ("9.9.9", 62) not in probe_mod.ABI_PROFILES

    def mutate(data: bytes) -> bytes:
        return data.replace(b"libjpeg-turbo version 3.2.0", b"libjpeg-turbo version 9.9.9")

    copy = _bundled_copy(tmp_path, mutate=mutate)
    assert probe_mod._embedded_turbo_version(str(copy)) == "9.9.9"
    ok, info, detail = probe_mod._verify_abi_binding(str(copy), None)
    assert ok is False
    assert info["embedded_turbo_version"] == "9.9.9"
    assert "no known ABI profile" in detail
    proc = _run_child(copy, abi_only=True)
    doc = json.loads(proc.stdout.decode().strip().splitlines()[-1])
    assert doc["status"] == "ABI_UNVERIFIED"
    assert "no known ABI profile" in doc["detail"]


def test_a2_parent_expectation_mismatch_rejected_in_child():
    """The child rejects expectations that disagree with the actual library."""
    probe_mod = _load_probe_module()
    binding = JPEG.native_abi_binding()
    ok, info, detail = probe_mod._verify_abi_binding(
        binding["library_path"],
        {"library_sha256": "0" * 64},
    )
    assert ok is False and "SHA-256 differs" in detail
    proc = _run_child(binding["library_path"], expectations={"library_sha256": "0" * 64}, abi_only=True)
    doc = json.loads(proc.stdout.decode().strip().splitlines()[-1])
    assert doc["status"] == "ABI_UNVERIFIED"
    ok2, _, detail2 = probe_mod._verify_abi_binding(
        binding["library_path"], {"libjpeg_turbo_version": "9.9.9"},
    )
    assert ok2 is False and "embedded libjpeg-turbo version differs" in detail2


def test_a2_unknown_platform_fails_closed(monkeypatch):
    """Non-x86_64 / non-Linux / non-64-bit platforms fail closed."""
    probe_mod = _load_probe_module()
    ok, detail = probe_mod._platform_ok()
    assert ok is True
    monkeypatch.setattr(probe_mod.platform, "machine", lambda: "aarch64")
    ok2, detail2 = probe_mod._platform_ok()
    assert ok2 is False and "aarch64" in detail2 and "expected" in detail2
    monkeypatch.undo()
    # Parent-side binding also records the platform it actually runs on.
    binding = JPEG.native_abi_binding()
    assert binding["platform"]["pointer_bits"] == 64
    assert binding["platform"]["long_bits"] == 64
    assert binding["platform"]["byteorder"] == "little"


def test_a2_probe_result_carries_abi_and_rejects_without_it(monkeypatch):
    """STRICT_PROBE_ABI_UNVERIFIED is distinct from probe "unavailable"."""
    monkeypatch.setattr(
        JPEG, "native_abi_binding",
        lambda lib_path=None: {
            "abi_ok": False, "abi_error": "simulated unknown native identity",
            "library_sha256": None,
        },
    )
    out = JPEG.inspect_jpeg_bytes(SUP.generate_valid_jpeg())
    assert out.accepted is False
    assert out.reason_code == "STRICT_PROBE_ABI_UNVERIFIED"
    assert out.strict_probe["status"] == "ABI_UNVERIFIED"
    assert "simulated unknown native identity" in out.detail


def test_a2_encoding_variants_accepted_with_verified_abi():
    from PIL import Image

    def encode(**kw):
        mode = kw.pop("mode", "RGB")
        buf = io.BytesIO()
        Image.new(mode, (320, 240), kw.pop("color", (40, 160, 60))).save(buf, format="JPEG", **kw)
        return buf.getvalue()

    for data in (
        encode(quality=75),
        encode(quality=75, progressive=True),
        encode(mode="L", color=90, quality=75),
        encode(quality=80, subsampling=0),
    ):
        out = JPEG.inspect_jpeg_bytes(data)
        assert out.accepted is True, (out.reason_code, out.detail)
        assert out.strict_probe["abi"]["abi_ok"] is True
        assert out.strict_probe["warnings"] == 0
