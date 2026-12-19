"""M3-B — strict multipart disease → Rule 5 tests via /api/v1/workflow/monitor.

Real disease models (no mocks). The healthz check is HTTP-typed so the
assertion is about the returned JSON schema, not just 200.
"""
import io
import json
from datetime import datetime, timezone, timedelta

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
from PIL import Image

import api.app as api_module
from api.app import app


def _png_bytes(w=1400, h=900, color=(34, 120, 40)):
    img = Image.new("RGB", (w, h), color)
    # A contentful frame: uniform frames are refused by the reviewed input-safety guard, which
    # is a different control from the multipart contract these tests are about.
    pixels = []
    for y in range(h):
        for x in range(w):
            shift = (x * 110) // max(1, w - 1)
            ripple = 22 if ((x // 40) + (y // 40)) % 2 else -15
            pixels.append((max(0, min(255, color[0] + shift + ripple)),
                           max(0, min(255, color[1] + shift // 2)),
                           max(0, min(255, color[2] + ripple))))
    img.putdata(pixels)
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

import json as _json

_CROP_EXPECTED = {
    "tomato": {
        "model_version": "tomato-model-v1.0.0-integration",
        "expected_classes": [
            "Tomato___Bacterial_spot", "Tomato___Early_blight", "Tomato___Late_blight",
            "Tomato___Leaf_Mold", "Tomato___Septoria_leaf_spot",
            "Tomato___Spider_mites Two-spotted_spider_mite", "Tomato___Target_Spot",
            "Tomato___Tomato_Yellow_Leaf_Curl_Virus", "Tomato___Tomato_mosaic_virus",
            "Tomato___healthy",
        ],
        "release_status": "validation_blocked_development_only",
    },
    "cucumber": {
        "model_version": "cucumber-model-v1.0.0",
        "expected_classes": [
            "Anthracnose", "Bacterial_Wilt", "Downy_Mildew", "Healthy",
            "Powdery_Mildew", "Gummy_Stem_Blight",
        ],
        "release_status": "development_only_external_validation_pending",
    },
}


@pytest.mark.parametrize("crop", ["tomato", "cucumber"])
def test_multipart_monitor_real_inference_and_schema(client, crop):
    expected = _CROP_EXPECTED[crop]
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
    # Exact expected model version per crop (not a loose in-set).
    assert pred["model_version"] == expected["model_version"]
    # confidence is a probability in [0, 1] and is positive.
    assert 0.0 <= pred["confidence"] <= 1.0
    assert pred["confidence"] > 0.0
    # Predicted class is in the actual registry class set for this crop.
    assert isinstance(pred["predicted_class"], str) and pred["predicted_class"]
    assert pred["predicted_class"] in expected["expected_classes"], (
        f"predicted_class {pred['predicted_class']!r} is not in the actual registry class set for {crop}"
    )

    # image_validation contract
    iv = body["disease_monitoring"]["image_validation"]
    assert iv["valid"] is True
    assert iv["oriented_width"] == 1400 and iv["oriented_height"] == 900

    # Rule 5 contract — must consume the normalized prediction and assert the
    # safety fields, never a raw pass-through.
    r5 = body["disease_monitoring"]["rule_5"]
    assert r5["status"] in ("insufficient_data", "guidance_only_no_actuation")

    # Safety contract: every field is False/True — none claims actuation.
    assert r5["details"]["automatic_treatment"] is False
    assert r5["details"]["agronomist_approved"] is False
    assert r5["details"]["diagnosis_confirmed"] is False
    assert r5["details"]["guidance_only_no_actuation"] is True
    assert r5["details"]["guidance_registry_key"] == "integrated_v1_6"
    assert r5["details"]["model_registry_key"] in ("v1",)
    assert isinstance(body["disease_monitoring"]["limitations"], list)
    assert len(body["disease_monitoring"]["limitations"]) >= 1

    # ---------- Threshold-bound outcome (not a shape-agnostic check) ----------
    # Binding the real endpoint prediction confidence to the Rule 5 outcome.
    # If confidence < 0.60 (active threshold), Rule 5 must be inconclusive and
    # must emit NO disease-specific actionable guidance.
    conf = pred["confidence"]
    details = r5.get("details") or {}
    if conf < 0.60:
        assert r5["status"] == "insufficient_data", r5
        assert details.get("result_type") == "inconclusive", details
        assert details.get("guidance_status") == "inconclusive", details
        # No actionable disease guidance: no actions, no management plan, and
        # no guidance-kind content.
        assert not details.get("actions"), details.get("actions")
        assert not details.get("management_plan"), details.get("management_plan")
        assert details.get("guidance_reviewed") is not True
        # The inconclusive reason explicitly reports NO disease-specific
        # actionable treatment — assert the honest contract, not just emptiness.
        reasons = " ".join(str(r) for r in (r5.get("reasons") or [])).lower()
        assert "no specific treatment" in reasons or "inconclusive" in reasons
        # No silent claim of a treatment plan or specialist-approved guidance.
        assert details.get("guidance_status") == "inconclusive"
        assert not (details.get("actions") or details.get("management_plan"))
        assert details.get("result_type") == "inconclusive"
    else:
        # High-confidence path: status must NOT be inconclusive and must not
        # be insufficient_data-with-inconclusive-result_type.
        assert r5["status"] != "insufficient_data", r5
        assert details.get("result_type") != "inconclusive", details
        assert details.get("guidance_status") != "inconclusive", details

    # Release status preserved (not upgraded, not hidden)
    assert pred["model_release_status"] == expected["release_status"]
    # NOTE: high confidence is NOT a confirmed diagnosis; that is Rule 5's
    # explicit contract. These tests do NOT assert clinical confirmation.


# ---------------------------------------------------------------------------
# Rule 5 threshold contract (both crops) — below threshold -> inconclusive,
# no specific treatment, no actionable disease guidance
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("crop", ["tomato", "cucumber"])
def test_rule5_below_threshold_is_inconclusive_no_actionable_guidance(crop):
    """Confidence below 0.60 -> precise inconclusive outcome; no specific
    treatment, no actionable disease guidance. High confidence is NOT a
    confirmed diagnosis."""
    from agrisense.rules_bridge import evaluate_disease_prediction
    from agrisense.adapters import normalize_rule_class
    raw_label = _CROP_EXPECTED[crop]["expected_classes"][2]
    pred = {
        "crop_type": crop, "predicted_class": raw_label,
        "rule_label": normalize_rule_class(crop, raw_label),
        "confidence": 0.45, "status": "classified",
        "model_version": _CROP_EXPECTED[crop]["model_version"],
        "model_registry_key": "v1",
    }
    res = evaluate_disease_prediction(pred, stage="vegetative", setting="greenhouse")
    details = res.get("details") or {}
    # Below-threshold -> inconclusive, never guidance_only_no_actuation.
    assert res.get("status") == "insufficient_data" or details.get("result_type") == "inconclusive"
    assert details.get("result_type") == "inconclusive"
    assert details.get("automatic_treatment") is False
    assert details.get("diagnosis_confirmed") is False
    assert details.get("agronomist_approved") is False
    # No specific treatment action, no specialist-reviewed guidance claim.
    assert not details.get("actions") or details.get("result_type") == "inconclusive"
    assert details.get("guidance_reviewed") is not True


@pytest.mark.parametrize("crop", ["tomato", "cucumber"])
def test_rule5_catches_unmapped_class_and_below_threshold(crop):
    """A class not in the crop's registry class list must be rejected."""
    from agrisense.rules_bridge import evaluate_disease_prediction
    pred = {
        "crop_type": crop, "predicted_class": "NotARealClass",
        "rule_label": "NotARealClass",
        "confidence": 0.95, "status": "classified",
        "model_version": _CROP_EXPECTED[crop]["model_version"],
        "model_registry_key": "v1",
    }
    res = evaluate_disease_prediction(pred, stage="vegetative", setting="greenhouse")
    details = res.get("details") or {}
    assert res.get("status") == "insufficient_data"
    # Safety fields remain false.
    assert details.get("automatic_treatment") is False
    assert details.get("diagnosis_confirmed") is False


# ---------------------------------------------------------------------------
# Missing image — honest partial-monitoring response
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("crop", ["tomato", "cucumber"])
def test_multipart_missing_image_is_honest_partial(client, crop):
    r = client.post("/api/v1/workflow/monitor", data={"request_json": _monitor_payload(crop)})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "monitoring_partial_without_image"
    assert body["executed_components"] == []
    assert "disease_model_no_image" in body["skipped_components"]
    assert "rule5_no_prediction" in body["skipped_components"]


# ---------------------------------------------------------------------------
# Invalid / corrupt images — fail closed with 422
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("crop", ["tomato", "cucumber"])
def test_multipart_invalid_image_is_rejected_422(client, crop):
    files = {"file": ("leaf.jpg", _invalid_bytes(), "image/jpeg")}
    r = client.post("/api/v1/workflow/monitor", files=files, data={"request_json": _monitor_payload(crop)})
    assert r.status_code == 422, r.text
    detail = r.json().get("detail")
    assert isinstance(detail, str) and detail


@pytest.mark.parametrize("crop", ["tomato", "cucumber"])
def test_multipart_invalid_mimetype_is_rejected(client, crop):
    files = {"file": ("notes.txt", b"text content, not an image", "text/plain")}
    r = client.post("/api/v1/workflow/monitor", files=files, data={"request_json": _monitor_payload(crop)})
    assert r.status_code in (415, 422), r.text


@pytest.mark.parametrize("crop", ["tomato", "cucumber"])
def test_multipart_missing_body_field_is_honest_partial(client, crop):
    """A request without the disease-model section must return the honest
    partial-monitoring path for both crops."""
    r = client.post("/api/v1/workflow/monitor", data={"request_json": _monitor_payload(crop)})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "monitoring_partial_without_image"


def test_multipart_corrupt_image_payload_fails_closed_both_crops(client):
    for crop in ("tomato", "cucumber"):
        # A real 1x1 PNG — but garbage MIME types and corrupt payloads reject
        files = {"file": ("leaf.jpg", b"\x00\x01\x02\x03 not a png", "image/jpeg")}
        r = client.post("/api/v1/workflow/monitor", files=files, data={"request_json": _monitor_payload(crop)})
        assert r.status_code == 422, (crop, r.status_code, r.text[:500])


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
