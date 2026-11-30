"""A2 CP02 — S4-F02 reproduction: standalone vs integrated error classification.

Hypothesis under test: an unexpected internal disease defect (or a contract
violation) must NOT be reported as a successful degraded workflow result;
genuine optional-component unavailability must degrade explicitly with a
machine-readable reason.

Seam: agrisense.api.predict is replaced at the single model-execution entry
point shared by the standalone route (disease_predict) and the integrated
workflow (monitor_with_optional_image imports disease_predict). Validation
logic, exception typing, route mapping and workflow classification are the
real consumer code.

Import order matters (documented M3-B hazard): torch before tensorflow.
"""
from __future__ import annotations

import torch  # noqa: F401  (must precede any tensorflow import)

import json

import pytest
from fastapi.testclient import TestClient

import agrisense.api as disease_api
from agrisense.adapters import ModelUnavailable, PredictionContractError
from agrisense.api import app as disease_app

import api.app as unified_module
from api.app import app as unified_app

from tests_disease.parallel_s4.helpers import synthetic_leaf_jpeg

disease_client = TestClient(disease_app)
workflow_client = TestClient(unified_app)

RAW = synthetic_leaf_jpeg()


def _monitor_payload(crop="tomato"):
    return json.dumps(
        {
            "environment": "greenhouse",
            "scenario": "monitor_existing_crop",
            "crop": crop,
            "stage": "vegetative",
            "farm": "a2cp02-f02",
            "plot": "plot-f02",
        }
    )


def _workflow_post(monkeypatch, exc):
    monkeypatch.setattr(disease_api, "predict", _raise(exc))
    return workflow_client.post(
        "/api/v1/workflow/monitor",
        files={"file": ("leaf.jpg", RAW, "image/jpeg")},
        data={"request_json": _monitor_payload()},
    )


def _standalone_post(monkeypatch, exc):
    monkeypatch.setattr(disease_api, "predict", _raise(exc))
    return disease_client.post(
        "/api/v1/disease/predict",
        data={"crop_type": "tomato", "setting": "greenhouse", "stage": "vegetative"},
        files={"file": ("leaf.jpg", RAW, "image/jpeg")},
    )


def _raise(exc):
    def _boom(*a, **kw):
        raise exc

    return _boom


# --------------------------------------------------------------------------
# Genuine unavailability -> typed 503 standalone; EXPLICIT degraded workflow
# --------------------------------------------------------------------------

def test_f02_genuine_unavailability_degrades_explicitly(monkeypatch):
    exc = ModelUnavailable("simulated ultralytics missing")
    # Standalone: DiseaseComponentUnavailable(503, reason) -> detail carries
    # the exact unavailable reason (HTTPException subclass, default shape).
    r = _standalone_post(monkeypatch, exc)
    assert r.status_code == 503
    assert r.json()["detail"] == "simulated ultralytics missing"
    # Integrated: EXPLICIT degraded success, machine-readable reason.
    r = _workflow_post(monkeypatch, exc)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "monitoring_partial_disease_unavailable"
    assert "monitoring_with_disease_result" not in body["status"]
    dm = body["disease_monitoring"]
    assert dm["status"] == "disease_inference_unavailable"
    assert dm["prediction"] is None
    assert dm["rule5_guidance"] is None
    assert dm["image_validation"] == "not_established"
    assert "unavailable" in dm["reason"].lower() or "did not complete" in dm["reason"].lower()
    assert "disease_model_unavailable" in body["skipped_components"]
    assert "rule5_no_prediction" in body["skipped_components"]
    executed = [str(x).lower() for x in (body.get("executed_components") or [])]
    assert not any("disease" in x for x in executed), executed


# --------------------------------------------------------------------------
# Contract violation -> loud failure on BOTH sides, never degraded success
# --------------------------------------------------------------------------

def test_f02_contract_violation_is_not_degraded_success(monkeypatch):
    exc = PredictionContractError("Unexpected adapter status: rejected")
    r = _standalone_post(monkeypatch, exc)
    assert r.status_code == 503
    # Contract errors surface the exact contract violation, not the generic
    # internal-failure message (route distinguishes exception types).
    assert r.json()["detail"] == "Unexpected adapter status: rejected"
    r = _workflow_post(monkeypatch, exc)
    assert r.status_code == 503, r.text
    body = r.json()
    # The workflow must NOT convert this into monitoring_partial_disease_unavailable.
    assert body.get("status") != "monitoring_partial_disease_unavailable"
    assert "monitoring_partial_disease_unavailable" not in json.dumps(body)


# --------------------------------------------------------------------------
# Unexpected internal defect -> loud failure on BOTH sides
# --------------------------------------------------------------------------

def test_f02_internal_defect_is_not_degraded_success(monkeypatch):
    exc = RuntimeError("simulated internal disease defect")
    r = _standalone_post(monkeypatch, exc)
    assert r.status_code == 503
    assert "Model inference failed; check server logs" in r.json()["detail"]
    r = _workflow_post(monkeypatch, exc)
    assert r.status_code == 503, r.text
    body = r.json()
    assert body.get("status") != "monitoring_partial_disease_unavailable"
    assert "monitoring_partial_disease_unavailable" not in json.dumps(body)


# --------------------------------------------------------------------------
# Invalid image on the integrated path -> 422 re-raised, not hidden
# --------------------------------------------------------------------------

def test_f02_invalid_image_not_masked_as_degraded(monkeypatch):
    # No predict seam needed: read_upload rejects before inference.
    r = workflow_client.post(
        "/api/v1/workflow/monitor",
        files={"file": ("leaf.jpg", b"not an image", "image/jpeg")},
        data={"request_json": _monitor_payload()},
    )
    assert r.status_code == 422, r.text
    body = r.json()
    assert body.get("status") != "monitoring_partial_disease_unavailable"
    assert "monitoring_partial_disease_unavailable" not in json.dumps(body)


def test_f02_unsupported_mime_not_masked_as_degraded():
    r = workflow_client.post(
        "/api/v1/workflow/monitor",
        files={"file": ("leaf.txt", b"plain text", "text/plain")},
        data={"request_json": _monitor_payload()},
    )
    assert r.status_code in (415, 422), r.text
    body = r.json()
    assert body.get("status") != "monitoring_partial_disease_unavailable"


# --------------------------------------------------------------------------
# Workflow genuinely reaches disease only with valid image+crop (control)
# --------------------------------------------------------------------------

def test_f02_control_missing_image_stays_explicit_partial():
    r = workflow_client.post(
        "/api/v1/workflow/monitor",
        data={"request_json": _monitor_payload()},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "monitoring_partial_without_image"
