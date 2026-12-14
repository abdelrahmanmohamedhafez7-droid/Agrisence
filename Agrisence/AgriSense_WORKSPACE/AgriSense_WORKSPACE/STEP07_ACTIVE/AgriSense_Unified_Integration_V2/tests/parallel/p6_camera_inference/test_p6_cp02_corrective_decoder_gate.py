"""P6 CP02-CORRECTIVE — P6-R07 pinned-decoder enforcement and strict decode.

The pinned Pillow 13.0.0 decoder is ENFORCED (fail-closed, no durable receipt
under an unapproved decoder), truncated-image recovery is forced off and
global Pillow state is inspected+restored, decoder warnings are rejections, and
the strict native warning probe closes the truncated-entropy+EOI case that
Pillow's own adapter cannot see. The exact malformed reproducer and the exact
15,728,640-byte positive boundary are preserved, plus valid encoding variants.

Evidence tier: ACTUAL_ISOLATED_IMPLEMENTATION (real Pillow 13.0.0 + the
approved wheel's own bundled libjpeg-turbo in an isolated subprocess).
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import p6_cp02_support as SUP  # noqa: E402

JPEG = SUP.JPEG
CAP = JPEG.OPERATIONAL_MAX_RAW_BYTES


@pytest.fixture(scope="module")
def valid_jpeg() -> bytes:
    return SUP.generate_valid_jpeg()


# --------------------------------------------------------------------------- #
# Pinned decoder enforcement (fail closed)
# --------------------------------------------------------------------------- #
def test_r07_decoder_identity_reports_enforced_approval():
    identity = JPEG.decoder_identity()
    assert identity["package"] == "Pillow"
    assert identity["version"] == "13.0.0"
    assert identity["expected_pinned_version"] == "13.0.0"
    assert identity["pinned_version_match"] is True
    assert identity["approved"] is True
    assert identity["jpg"] is True and identity["libjpeg_turbo"] is True
    assert identity["jpg_api_version"] == "6.2"
    assert identity["libjpeg_turbo_version"] == "3.2.0"
    assert identity["approval_error"] == ""


def test_r07_unapproved_decoder_version_fails_closed(valid_jpeg, monkeypatch):
    """A decoder version other than the pin yields no durable receipt."""
    monkeypatch.setattr(JPEG, "APPROVED_DECODER_VERSION", "99.0.0")
    identity = JPEG.decoder_identity()
    assert identity["approved"] is False
    assert "DECODER_VERSION_MISMATCH" in identity["approval_error"]
    out = JPEG.inspect_jpeg_bytes(valid_jpeg)
    assert out.accepted is False
    assert out.reason_code == "DECODER_NOT_APPROVED"


def test_r07_missing_decoder_package_fails_closed(valid_jpeg):
    """With Pillow unimportable, the validator refuses (no durable receipt)."""
    import base64
    import subprocess

    script = (
        "import base64, sys, json\n"
        "class _Blocker:\n"
        "    def find_spec(self, name, path=None, target=None):\n"
        "        if name == 'PIL' or name.startswith('PIL.'):\n"
        "            raise ImportError('blocked PIL for decoder-gate test')\n"
        "        return None\n"
        "sys.meta_path.insert(0, _Blocker())\n"
        "for m in list(sys.modules):\n"
        "    if m == 'PIL' or m.startswith('PIL.'):\n"
        "        del sys.modules[m]\n"
        "sys.path.insert(0, %r)\n"
        "from scripts.parallel.p6_camera_inference import p6_jpeg_validator as JPEG\n"
        "raw = base64.b64decode(sys.stdin.read())\n"
        "out = JPEG.inspect_jpeg_bytes(raw)\n"
        "print(json.dumps({'accepted': out.accepted, 'code': out.reason_code,"
        " 'approved': out.decoder.get('approved'), 'err': out.decoder.get('approval_error')}))\n"
    ) % str(SUP.BACKEND)
    proc = subprocess.run(
        [sys.executable, "-c", script], input=base64.b64encode(valid_jpeg).decode(),
        capture_output=True, text=True, timeout=120, cwd=str(SUP.BACKEND),
    )
    assert proc.returncode == 0, proc.stderr
    doc = json.loads(proc.stdout.strip().splitlines()[-1])
    assert doc["accepted"] is False
    assert doc["code"] == "DECODER_NOT_APPROVED"
    assert doc["approved"] is False
    assert "DECODER_PACKAGE_UNAVAILABLE" in (doc["err"] or "")


# --------------------------------------------------------------------------- #
# Truncated-image recovery off + global state restored
# --------------------------------------------------------------------------- #
def test_r07_truncated_recovery_is_forced_off_and_global_state_restored(valid_jpeg):
    from PIL import Image, ImageFile

    before_max = Image.MAX_IMAGE_PIXELS
    before_trunc = ImageFile.LOAD_TRUNCATED_IMAGES
    # Even if some other code had left truncated recovery ON, the validator
    # turns it off for its guarded decode and restores the caller's prior state.
    ImageFile.LOAD_TRUNCATED_IMAGES = True
    try:
        out = JPEG.inspect_jpeg_bytes(valid_jpeg)
        assert out.accepted is True
        assert ImageFile.LOAD_TRUNCATED_IMAGES is True, "prior global state must be restored"
        assert Image.MAX_IMAGE_PIXELS == before_max
    finally:
        ImageFile.LOAD_TRUNCATED_IMAGES = before_trunc
    # And in the default state it stays False after the call.
    ImageFile.LOAD_TRUNCATED_IMAGES = False
    out2 = JPEG.inspect_jpeg_bytes(valid_jpeg)
    assert out2.accepted is True
    assert ImageFile.LOAD_TRUNCATED_IMAGES is False
    assert Image.MAX_IMAGE_PIXELS == before_max


def test_r07_guarded_decode_forces_truncated_off_for_the_call(monkeypatch, valid_jpeg):
    """The validator sets LOAD_TRUNCATED_IMAGES=False while decoding."""
    from PIL import ImageFile

    seen = {}
    real_load = ImageFile.ImageFile.load

    def spy(self, *a, **kw):
        seen["during"] = ImageFile.LOAD_TRUNCATED_IMAGES
        return real_load(self, *a, **kw)

    monkeypatch.setattr(ImageFile.ImageFile, "load", spy)
    ImageFile.LOAD_TRUNCATED_IMAGES = True
    try:
        out = JPEG.inspect_jpeg_bytes(valid_jpeg)
        assert out.accepted is True
        assert seen["during"] is False, "validator must force truncated recovery off"
        assert ImageFile.LOAD_TRUNCATED_IMAGES is True
    finally:
        ImageFile.LOAD_TRUNCATED_IMAGES = False


# --------------------------------------------------------------------------- #
# The exact P6-R07 reproducer (previously accepted) is now rejected
# --------------------------------------------------------------------------- #
def test_r07_exact_malformed_reproducer_is_rejected_with_native_warning():
    malformed = SUP.generate_malformed_truncated_with_eoi()
    assert len(malformed) == SUP.MALFORMED_TRUNCATED_WITH_EOI_LENGTH == 916
    digest = hashlib.sha256(malformed).hexdigest()
    assert digest == SUP.MALFORMED_TRUNCATED_WITH_EOI_SHA256
    out = JPEG.inspect_jpeg_bytes(malformed, expected_length=len(malformed),
                                  expected_sha256=digest)
    assert out.accepted is False
    assert out.reason_code == "JPEG_DECODER_WARNINGS"
    assert out.strict_probe["available"] is True
    assert out.strict_probe["warnings"] == 1
    assert out.strict_probe["library"].endswith(".so.62.4.0")
    assert out.strict_probe["library_source"] in ("proc_self_maps", "pillow_libs_bundled")


def test_r07_service_rejects_malformed_reproducer_no_receipt(tmp_path):
    malformed = SUP.generate_malformed_truncated_with_eoi()
    service, bs, rs, root = SUP.make_service(tmp_path)
    admission = SUP.make_admission()
    env = SUP.make_upload_envelope(malformed, version=SUP.F01.PROTOCOL_VERSION_V2)
    result = service.ingest(env, malformed, admission=admission)
    assert result.accepted is False
    assert result.reason_code == "JPEG_DECODER_WARNINGS"
    assert result.receipt is None
    assert rs.lookup(admission.scope, admission.capture_id) is None
    assert not rs.path.exists() or rs.conflict_count(admission.scope, admission.capture_id) == 0


def test_r07_extraneous_bytes_warning_case_rejected():
    """A second independent native warning class: extraneous bytes before EOI."""
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (320, 240), (40, 160, 60)).save(buf, format="JPEG", quality=75)
    v = buf.getvalue()
    payload = v[:-2] + b"\xde\xad\xbe\xef" * 2 + b"\xff\xd9"
    out = JPEG.inspect_jpeg_bytes(payload)
    assert out.accepted is False
    assert out.reason_code == "JPEG_DECODER_WARNINGS"
    assert out.strict_probe["warnings"] >= 1


# --------------------------------------------------------------------------- #
# Positive boundary + encoding variants preserved with a clean strict probe
# --------------------------------------------------------------------------- #
def test_r07_exact_15728640_boundary_jpeg_still_accepted(valid_jpeg):
    exact = SUP.pad_jpeg_with_com(valid_jpeg, CAP)
    assert len(exact) == 15728640
    out = JPEG.inspect_jpeg_bytes(exact)
    assert out.accepted is True
    assert out.reason_code == "OK"
    assert out.strict_probe["warnings"] == 0
    assert out.strict_probe["status"] == "OK"


def test_r07_positive_encoding_variants_have_zero_native_warnings():
    from PIL import Image

    def encode(**kw):
        mode = kw.pop("mode", "RGB")
        size = kw.pop("size", (320, 240))
        color = kw.pop("color", (40, 160, 60))
        buf = io.BytesIO()
        Image.new(mode, size, color).save(buf, format="JPEG", **kw)
        return buf.getvalue()

    variants = {
        "baseline_q75": encode(quality=75),
        "baseline_q70_default": encode(quality=70),
        "grayscale": encode(mode="L", color=90, quality=75),
        "progressive": encode(quality=75, progressive=True),
        "subsampling_0": encode(quality=80, subsampling=0),
        "subsampling_1": encode(quality=80, subsampling=1),
        "subsampling_2": encode(quality=80, subsampling=2),
        "optimized": encode(quality=75, optimize=True),
        "high_quality_95": encode(quality=95),
        "minimum_side_96": encode(size=(96, 96)),
    }
    for name, data in variants.items():
        out = JPEG.inspect_jpeg_bytes(data)
        assert out.accepted is True, (name, out.reason_code, out.detail)
        assert out.strict_probe["warnings"] == 0, name
        assert out.strict_probe["available"] is True


# --------------------------------------------------------------------------- #
# Strict probe isolation / fail-closed behavior
# --------------------------------------------------------------------------- #
def test_r07_libjpeg_discovery_reports_bundled_library():
    lib = JPEG._bundled_libjpeg_path()
    assert lib["path"] is not None
    assert os.path.basename(lib["path"]).startswith("libjpeg-")
    assert lib["source"] in ("proc_self_maps", "pillow_libs_bundled")


def test_r07_strict_probe_unavailable_fails_closed(monkeypatch, valid_jpeg):
    monkeypatch.setattr(
        JPEG, "_bundled_libjpeg_path",
        lambda: {"path": None, "source": "unavailable", "detail": "simulated missing lib"},
    )
    out = JPEG.inspect_jpeg_bytes(valid_jpeg)
    assert out.accepted is False
    assert out.reason_code == "STRICT_NATIVE_PROBE_UNAVAILABLE"
    assert out.strict_probe["available"] is False


def test_r07_strict_probe_child_crash_fails_closed(monkeypatch, valid_jpeg, tmp_path):
    # A child script that always exits 97 (libjpeg fatal error path) must fail closed.
    bad_child = tmp_path / "bad_child.py"
    bad_child.write_text(
        "import os, sys\n"
        "os.write(2, b'simulated fatal\\n')\n"
        "os._exit(97)\n"
    )
    monkeypatch.setattr(JPEG, "_strict_probe_script_path", lambda: bad_child)
    out = JPEG.inspect_jpeg_bytes(valid_jpeg)
    assert out.accepted is False
    assert out.reason_code == "DECODER_STRICT_PROBE_FAILED"
    assert out.strict_probe["available"] is True
    assert out.strict_probe["status"] == "FAILED"


def test_r07_strict_probe_timeout_fails_closed(monkeypatch, valid_jpeg, tmp_path):
    slow_child = tmp_path / "slow_child.py"
    slow_child.write_text("import time\ntime.sleep(5)\n")
    monkeypatch.setattr(JPEG, "_strict_probe_script_path", lambda: slow_child)
    monkeypatch.setattr(JPEG, "_STRICT_PROBE_TIMEOUT_SECONDS", 0.2)
    out = JPEG.inspect_jpeg_bytes(valid_jpeg)
    assert out.accepted is False
    assert out.reason_code == "STRICT_NATIVE_PROBE_UNAVAILABLE"
    assert "timeout" in out.detail


def test_r07_isolated_child_decodes_independently():
    """The strict probe child alone reproduces OK vs WARNING on stdin bytes."""
    lib = JPEG._bundled_libjpeg_path()
    script = JPEG._strict_probe_script_path()
    assert lib["path"] and script is not None
    import subprocess

    valid = SUP.generate_valid_jpeg()
    malformed = SUP.generate_malformed_truncated_with_eoi()
    proc_v = subprocess.run(
        [sys.executable, "-I", str(script), lib["path"]], input=valid,
        capture_output=True, timeout=60,
    )
    doc_v = json.loads(proc_v.stdout.decode().strip())
    assert proc_v.returncode == 0 and doc_v["status"] == "OK" and doc_v["warnings"] == 0
    proc_m = subprocess.run(
        [sys.executable, "-I", str(script), lib["path"]], input=malformed,
        capture_output=True, timeout=60,
    )
    doc_m = json.loads(proc_m.stdout.decode().strip())
    assert proc_m.returncode == 0 and doc_m["status"] == "WARNING" and doc_m["warnings"] == 1
