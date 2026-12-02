"""Lane-local helpers for A2 parallel S4 disease compatibility tests.

New file under the authorized path tests_disease/parallel_s4/**.
Provides bounded deterministic fixtures and sandboxed-registry builders.
No production code is imported for mutation; sandboxes copy files into tmp.
"""
from __future__ import annotations

import hashlib
import io
import json
import shutil
from pathlib import Path

from PIL import Image

from agrisense.registry import ROOT as REAL_ROOT

# Deterministic synthetic fixture identity used since CP01 smoke (NOT a real
# plant photograph): 1400x900 RGB(70,135,70) JPEG quality=90.
SYNTHETIC_JPEG_SHA256 = "a419254d963c3a56f200903030065ce2b86a91e35310540fc9cad679f1782657"
SYNTHETIC_JPEG_BYTES = 20693


def image_bytes(
    size=(1400, 900),
    color=(70, 135, 70),
    fmt="JPEG",
    quality=90,
    mode="RGB",
) -> bytes:
    img = Image.new(mode, size, color)
    buf = io.BytesIO()
    if fmt == "JPEG":
        img.save(buf, format="JPEG", quality=quality)
    else:
        img.save(buf, format=fmt)
    return buf.getvalue()


def synthetic_leaf_jpeg() -> bytes:
    """Byte-identical to the CP01 synthetic fixture (q90)."""
    return image_bytes(size=(1400, 900), color=(70, 135, 70), fmt="JPEG", quality=90)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as src:
        for chunk in iter(lambda: src.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def multipart(img: bytes, crop: str, filename="leaf.jpg", ctype="image/jpeg", **forms):
    files = {"file": (filename, img, ctype)}
    data = {"crop_type": crop}
    data.update({k: str(v) for k, v in forms.items() if v is not None})
    return files, data


def sandbox_model_registry(tmp_path: Path, monkeypatch, extra_files=()):
    """Copy model_registry.json (+ optional extra relative files) into tmp and
    retarget agrisense.registry to the copy. Returns the sandbox ROOT."""
    from agrisense import registry

    sandbox = tmp_path / "regroot"
    sandbox.mkdir(parents=True, exist_ok=True)
    shutil.copy2(REAL_ROOT / "model_registry.json", sandbox / "model_registry.json")
    for rel in extra_files:
        src = REAL_ROOT / rel
        dst = sandbox / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    monkeypatch.setattr(registry, "ROOT", sandbox)
    monkeypatch.setattr(registry, "REGISTRY_PATH", sandbox / "model_registry.json")
    return sandbox


def canned_raw(crop: str, label=None, confidence=0.91, status="classified", version=None):
    """Deterministic model-execution output matching adapters.predict's raw
    contract for the active entry of `crop` (transport-partition seam)."""
    from agrisense.registry import select_model

    _ver, entry = select_model(crop, None)
    return {
        "status": status,
        "model_version": version if version is not None else entry["version"],
        "predicted_class": label if label is not None else entry["classes"][0],
        "confidence": confidence,
    }


class FakeAdapter:
    """Deterministic fault/contract-seam adapter; never executes real science."""

    def __init__(self, raw):
        self._raw = raw

    def predict(self, image):  # noqa: ARG002 - consumer signature required
        if isinstance(self._raw, Exception):
            raise self._raw
        return self._raw  # returned verbatim; adapters.predict validates shape


def patch_adapters_predict(monkeypatch, raw):
    """Replace agrisense.adapters.get_adapter so predict() consumes `raw`.

    Replaces only the model-execution boundary; adapters.predict validation
    logic (status/version/label/confidence checks) remains the real consumer.
    """
    from agrisense import adapters

    def _fake(crop, version, sha):  # noqa: ARG001
        return FakeAdapter(raw)

    monkeypatch.setattr(adapters, "get_adapter", _fake)
