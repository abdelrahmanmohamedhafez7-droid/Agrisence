"""G06-S02-R1 CP04 — input safety at the inference boundary, and the legacy unscoped workflow.

Two separate questions, two separate sets of controls.

**Input safety.** S02 measured that the frozen cucumber package scores a uniform grey frame
`Downy_Mildew 32.78 accepted`. That is a property of the *model*, and the model is frozen: its
weights, its policy and its algorithms may not be edited to make the boundary look safe.
So the refusal lives at the boundary — `agrisense.images.require_usable_content` for the public
`/api/v1/disease/predict` path and the approved-runtime path G03 uses. The controls below
  * drive the public endpoint with a contentless frame and require a refusal (no result),
  * drive the *package itself* with the same frame and require its unchanged raw answer, which
    is how we prove the refusal was added at the boundary and not baked into the science,
  * drive a G03 capture of the same frame and require a refusal, not a published result,
  * and show that a real, provenance-recorded leaf image still passes both boundaries.

**The legacy unscoped workflow.** An evaluation with no farm/plot is admitted on the permission
alone (S02 CP00) and claims no scope. What has to be true is that it cannot read or mutate
another tenant's protected durable state. The controls here measure exactly that: the durable
store is unchanged by an unscoped evaluation, a scoped tenant's persisted irrigation state is
not reported to it, and the only writer of that state — the trusted-adapter route — refuses
without the internal credential.
"""
from __future__ import annotations

import hashlib
import io
import os
from datetime import datetime, timezone

import pytest
from PIL import Image

from tests import trusted_adapter_support
from tests.g01_test_support import authenticated_client


def _jpeg(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=90)
    return buffer.getvalue()


def _grey(w=640, h=480) -> bytes:
    return _jpeg(Image.new("RGB", (w, h), (128, 128, 128)))


def _leaf_artifact() -> bytes:
    """A provenance-recorded still image carried in this repository's evidence set."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                        "docs", "M3", "central_integration", "evidence", "g06", "s02-runtime",
                        "artifacts", "cucumber-leaf-closeup-plant-disease-symp-1.jpg")
    if not os.path.exists(path):
        pytest.skip("provenance-recorded leaf artifact not present in this checkout")
    with open(path, "rb") as handle:
        return handle.read()


# --------------------------------------------------------------------------- #
# 1. The boundary refuses a contentless frame; the scientific package is untouched
# --------------------------------------------------------------------------- #
def test_the_public_inference_boundary_refuses_a_contentless_frame():
    from agrisense.api import app
    from agrisense.images import InvalidImage, require_usable_content
    from agrisense.api import app as _app  # noqa: F401 - import side effects only

    response = authenticated_client(app).post(
        "/api/v1/disease/predict",
        files={"file": ("grey.jpg", _grey(), "image/jpeg")},
        data={"crop_type": "cucumber"})
    assert response.status_code == 422, response.text
    assert "no usable content" in response.text

    with pytest.raises(InvalidImage) as refused:
        require_usable_content(Image.open(io.BytesIO(_grey())).convert("RGB"))
    assert "no usable content" in str(refused.value)


def test_the_frozen_package_still_answers_the_same_frame_unchanged():
    """The refusal is at the boundary. The science was not edited to produce it."""
    package = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                           "models", "cucumber", "v1")
    if not os.path.exists(os.path.join(package, "bestmodel.pt")):
        pytest.skip("shipped cucumber package not present in this checkout")
    try:
        import torch  # noqa: F401
        import ultralytics  # noqa: F401
    except Exception:                                     # noqa: BLE001
        pytest.skip("qualified runtime absent (measured, not assumed)")

    # In an isolated process: importing the package puts `inference` on sys.path, which must
    # never leak into the qualification session.
    import json
    import subprocess
    import sys

    script = (
        "import json, sys, io\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "from inference import CucumberHybrid\n"
        "out = CucumberHybrid(package_dir=sys.argv[1], device='cpu').predict(io.BytesIO(bytes.fromhex(sys.argv[2])))\n"
        "print(json.dumps(out))\n")
    completed = subprocess.run([sys.executable, "-B", "-c", script, package, _grey().hex()],
                               capture_output=True, text=True, timeout=600)
    assert completed.returncode == 0, completed.stderr[-2000:]
    result = json.loads(completed.stdout.strip().splitlines()[-1])
    # The measured behaviour that motivates the boundary guard — reproduced, not "fixed".
    assert set(result) == {"predicted_class", "confidence", "status", "model_version"}
    assert result["status"] == "accepted"


def test_a_real_recorded_leaf_image_still_passes_both_boundaries():
    from agrisense.api import app
    from agrisense.images import require_usable_content

    raw = _leaf_artifact()
    require_usable_content(Image.open(io.BytesIO(raw)).convert("RGB"))
    response = authenticated_client(app).post(
        "/api/v1/disease/predict",
        files={"file": ("leaf.jpg", raw, "image/jpeg")},
        data={"crop_type": "cucumber"})
    assert response.status_code in (200, 503), response.text   # 503 only if the model is absent
    if response.status_code == 200:
        assert response.json()["image_validation"]["content_check"]["contentless"] is False
        assert response.json()["prediction"]["status"] in {"accepted", "inconclusive", "classified"}


def test_the_g03_boundary_refuses_a_contentless_capture(tmp_path):
    """G03 must record a refusal, never a published result, for a contentless capture."""
    from services.g03.model import load_approved_pin
    from tests.g04 import _support as support4

    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    try:
        pin = load_approved_pin(repo_root)
    except Exception:                                     # noqa: BLE001
        pytest.skip("approved model pin unavailable in this checkout")
    if not pin.runtime_available:
        pytest.skip("qualified runtime absent (measured, not assumed)")

    from services.g03.constants import STATE_TERMINAL_FAILURE
    from tests.g03 import _support as g03_support

    os.makedirs(str(tmp_path), mode=0o700, exist_ok=True)
    world = g03_support.provision(tmp_path, name="allocation")
    lifecycle = g03_support.lifecycle(world, tmp_path, require_actual=True, name="g03-grey")
    captured = lifecycle.ingest(binding=world["binding"], raw_bytes=_grey(320, 320))
    state_dir = os.path.join(str(tmp_path), "g03-grey", "state")
    from services.g04.facts import g03_capture_evidence

    evidence = None
    for _ in range(4):
        lifecycle.worker_pass(worker_id="g03-worker-grey")
        evidence = g03_capture_evidence(state_dir, captured["capture_id"])
        if evidence["stage"] not in {"INFERENCE_PENDING", "NO_ADMITTED_CAPTURE"}:
            break
    assert evidence["stage"] == STATE_TERMINAL_FAILURE, evidence
    assert evidence["stage"] != "RESULT_AVAILABLE"


# --------------------------------------------------------------------------- #
# 2. The legacy unscoped evaluation cannot touch protected durable state
# --------------------------------------------------------------------------- #
def _state_digest(api_module) -> str:
    store = api_module.store
    digest = hashlib.sha256()
    with store._lock, store._connect() as connection:      # noqa: SLF001 - control only
        for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
            digest.update(row[0].encode())
            for record in connection.execute(f"SELECT * FROM {row[0]} ORDER BY 1"):
                digest.update(repr(record).encode())
    return digest.hexdigest()


def _app(tmp_path, monkeypatch):
    import api.app as api_module
    from services.persistence import GreenhouseStore

    monkeypatch.setattr(api_module, "predictor", None)
    monkeypatch.setattr(api_module, "crop_router", None)
    monkeypatch.setattr(api_module, "models_loaded", False)
    monkeypatch.setattr(api_module, "store",
                        GreenhouseStore(os.path.join(str(tmp_path), "unscoped.sqlite3")))
    return api_module


def _irrigation_request() -> dict:
    return {
        "environment": "greenhouse", "scenario": "monitor_existing_crop", "crop": "cucumber",
        "stage": "vegetative",
        "irrigation": {"method": "drip", "medium": "rockwool", "local_time": "08:00",
                       "last_irrigation_hours": 30, "planned_today_liters": 4.0},
    }


def test_an_unscoped_evaluation_mutates_no_protected_durable_state(tmp_path, monkeypatch):
    api_module = _app(tmp_path, monkeypatch)
    client = authenticated_client(api_module.app)
    before = _state_digest(api_module)
    response = client.post("/api/v1/workflow/evaluate", json=_irrigation_request())
    assert response.status_code == 200, response.text
    assert response.json().get("scope") == {"farm": None, "plot": None}
    assert _state_digest(api_module) == before


def test_an_unscoped_evaluation_cannot_read_another_tenants_persisted_state(tmp_path, monkeypatch):
    """A scoped tenant writes protected state through the trusted adapter; the unscoped
    evaluation must not see it, and must report its own empty baseline instead."""
    api_module = _app(tmp_path, monkeypatch)
    headers = trusted_adapter_support.adapter_headers(monkeypatch)
    adapter = authenticated_client(api_module.app, headers=headers)

    seeded = adapter.put("/api/v1/irrigation/state", json={
        "crop": "cucumber", "medium": "rockwool", "method": "drip",
        "farm": "farm-alpha", "plot": "plot-1",
        "state": {"daily_used_liters": 42.0, "last_dose_local_date": "2026-12-18"}})
    assert seeded.status_code in (200, 204), seeded.text

    response = adapter.post("/api/v1/workflow/evaluate", json=_irrigation_request())
    assert response.status_code == 200, response.text
    body = response.json()
    assert body.get("scope") == {"farm": None, "plot": None}
    serialized = str(body)
    assert "42.0" not in serialized and "2026-12-18" not in serialized


def test_the_only_writer_of_that_state_refuses_without_the_internal_credential(tmp_path,
                                                                              monkeypatch):
    api_module = _app(tmp_path, monkeypatch)
    trusted_adapter_support.adapter_headers(monkeypatch)
    response = authenticated_client(api_module.app).put("/api/v1/irrigation/state", json={
        "crop": "cucumber", "medium": "rockwool", "method": "drip",
        "farm": "farm-alpha", "plot": "plot-1",
        "state": {"daily_used_liters": 1.0}})
    assert response.status_code == 403, response.text
    assert "trusted internal adapter credential" in response.text
