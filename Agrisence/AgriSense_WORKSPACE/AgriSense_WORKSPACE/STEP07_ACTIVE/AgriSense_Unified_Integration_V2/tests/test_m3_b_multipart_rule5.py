"""M3-B — strict multipart disease → Rule 5 tests via /api/v1/workflow/monitor.

Real disease models (no mocks). The healthz check is HTTP-typed so the
assertion is about the returned JSON schema, not just 200.
"""
import io
import json
from datetime import datetime, timezone, timedelta

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import api.app as api_module
from api.app import app


def _png_bytes(w=1400, h=900, color=(34, 120, 40)):
    img = Image.new("RGB", (w, h), color)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def _invalid_bytes():
    return b"this is not a valid image payload at all"


def _monitor_payload(crop, scenario="monitor_existing_crop"):
    """Return the request_json string for the monitor endpoint."""
    return json.dumps({
        "environment": "greenhouse",
        "scenario": scenario,
        "crop": crop,
        "stage": "vegetative",
        "farm": "m3b-multipart",
        "plot": "plot-strict",
    })


@pytest.fixture()
def client():
    return TestClient(app)


# ---------------------------------------------------------------------------
# Positive multipart inference — tomato and cucumber
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("crop,expected_prefix", [
    ("tomato", "Tomato___"),
    ("cucumber", ""),
])
def test_multipart_monitor_real_inference_and_schema(client, crop, expected_prefix):
    files = {"file": ("leaf.jpg", _png_bytes(), "image/jpeg")}
    r = client.post("/api/v1/workflow/monitor", files=files, data={"request_json": _monitor_payload(crop)})
    assert r.status_code == 200, r.text
    body = r.json()

    # Top-level shape
    assert body["status"] == "monitoring_with_disease_result"
    assert body["scope"] == {"farm": "m3b-multipart", "plot": "plot-strict"}
    assert "disease_model" in body["executed_components"]
    assert "rule5_disease" in body["executed_components"]

    # Prediction contract (real model outputs)
    pred = body["disease_monitoring"]["prediction"]
    assert pred["crop_type"] == crop
    assert pred["status"] in ("classified", "inconclusive")
    assert pred["model_version"] in ("tomato-model-v1.0.0-integration", "cucumber-model-v1.0.0")
    assert 0.0 <= pred["confidence"] <= 1.0
    assert pred["confidence"] > 0.0
    assert isinstance(pred["predicted_class"], str) and pred["predicted_class"]
    if expected_prefix:
        assert pred["predicted_class"].startswith(expected_prefix)

    # image_validation contract
    iv = body["disease_monitoring"]["image_validation"]
    assert iv["valid"] is True
    assert iv["oriented_width"] == 1400 and iv["oriented_height"] == 900

    # Rule 5 contract
    r5 = body["disease_monitoring"]["rule_5"]
    assert r5["status"] in ("insufficient_data", "guidance_only_no_actuation")
    assert r5["details"]["automatic_treatment"] is False
    assert r5["details"]["agronomist_approved"] is False
    assert r5["details"]["diagnosis_confirmed"] is False
    assert r5["details"]["guidance_only_no_actuation"] is True
    assert r5["details"]["guidance_registry_key"] == "integrated_v1_6"
    assert r5["details"]["guidance_status"] in ("inconclusive", "advisory_only")
    assert r5["details"]["model_registry_key"] in ("v1",)
    assert isinstance(body["disease_monitoring"]["limitations"], list)
    assert len(body["disease_monitoring"]["limitations"]) >= 1

    # Release status preserved (not upgraded, not hidden)
    if crop == "tomato":
        assert pred["model_release_status"] == "validation_blocked_development_only"
    else:
        assert pred["model_release_status"] == "development_only_external_validation_pending"


# ---------------------------------------------------------------------------
# Missing image — honest partial-monitoring response
# ---------------------------------------------------------------------------

def test_multipart_missing_image_is_honest_partial(client):
    r = client.post("/api/v1/workflow/monitor", data={"request_json": _monitor_payload("tomato")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "monitoring_partial_without_image"
    assert body["executed_components"] == []
    assert "disease_model_no_image" in body["skipped_components"]
    assert "rule5_no_prediction" in body["skipped_components"]


# ---------------------------------------------------------------------------
# Invalid / corrupt images — fail closed with 422
# ---------------------------------------------------------------------------

def test_multipart_invalid_image_is_rejected_422(client):
    files = {"file": ("leaf.jpg", _invalid_bytes(), "image/jpeg")}
    r = client.post("/api/v1/workflow/monitor", files=files, data={"request_json": _monitor_payload("tomato")})
    assert r.status_code == 422, r.text
    detail = r.json().get("detail")
    assert isinstance(detail, str) and detail


def test_multipart_invalid_mimetype_is_rejected(client):
    files = {"file": ("notes.txt", b"text content, not an image", "text/plain")}
    r = client.post("/api/v1/workflow/monitor", files=files, data={"request_json": _monitor_payload("tomato")})
    assert r.status_code in (415, 422), r.text


# ---------------------------------------------------------------------------
# Farm/plot scoping — never silently inherits another scope
# ---------------------------------------------------------------------------

def test_multipart_scope_is_echoed_not_defaulted(client):
    files = {"file": ("leaf.jpg", _png_bytes(), "image/jpeg")}
    req = json.loads(_monitor_payload("tomato"))
    req["farm"] = "farm-strict-alpha"
    req["plot"] = "plot-strict-alpha"
    r = client.post("/api/v1/workflow/monitor", files=files, data={"request_json": json.dumps(req)})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["scope"] == {"farm": "farm-strict-alpha", "plot": "plot-strict-alpha"}
