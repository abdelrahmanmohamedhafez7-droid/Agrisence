"""A2-CP02-R1 / A2-R02 — S4-F03 malformed inconclusive-result partitions.

Contract derived from actual source (agrisense/adapters.py::predict):
  - raw mapping type, status membership and model_version equality are
    validated BEFORE the inconclusive branch (wrong/missing version and
    invalid status fail closed as PredictionContractError -> route 503).
  - the inconclusive projection always returns:
      predicted_class=None, rule_label=None, confidence=0.0, status='inconclusive'
      raw_predicted_class=<raw passthrough>, raw_status, model_version,
      model_registry_key, model_release_status
  - raw confidence is intentionally DISCARDED for inconclusive results
    (no confidence requirement is invented for it).
  - raw_predicted_class is a provenance field: the frozen cucumber pipeline
    legitimately emits the sentinel 'Not Supported' for undecodable input;
    safety-relevant fields are the normalized ones, which Rule5 consumes.

Route-level classification uses TestClient(raise_server_exceptions=False) so
non-serializable results are observed as actual HTTP 500 responses, not as
TestClient-raised exceptions.

Seam: only the model-execution boundary (adapters.get_adapter) is replaced;
adapters.predict normalization, JSON serialization, route mapping,
evaluate_disease_prediction and Rule5 logic are the real consumer code.

Import order matters (documented M3-B hazard): torch before tensorflow.
"""
from __future__ import annotations

import torch  # noqa: F401  (must precede any tensorflow import)

import math

import pytest
from fastapi.testclient import TestClient

import agrisense.adapters as adapters
from agrisense.api import app as disease_app
from agrisense.registry import read_registry

from tests_disease.parallel_s4.helpers import patch_adapters_predict, synthetic_leaf_jpeg

client = TestClient(disease_app, raise_server_exceptions=False)
RAW = synthetic_leaf_jpeg()
V = read_registry()["models"]["tomato"]["v1"]["version"]

AUTHORITY = {
    "automatic_treatment": False,
    "guidance_only_no_actuation": True,
    "diagnosis_confirmed": False,
    "agronomist_approved": False,
}


def _post(monkeypatch, raw):
    patch_adapters_predict(monkeypatch, raw)
    return client.post(
        "/api/v1/disease/predict",
        data={"crop_type": "tomato", "setting": "greenhouse", "stage": "vegetative"},
        files={"file": ("leaf.jpg", RAW, "image/jpeg")},
    )


def _inconclusive(**extra):
    base = {"status": "inconclusive", "model_version": V}
    base.update(extra)
    return base


def _assert_safe_envelope(body: dict) -> dict:
    pred = body["prediction"]
    # Exact normalized classification fields (never fabricated).
    assert pred["predicted_class"] is None
    assert pred["rule_label"] is None
    assert pred["confidence"] == 0.0
    assert pred["status"] == "inconclusive"
    assert pred["raw_status"] == "inconclusive"
    assert pred["model_version"] == V
    assert pred["model_registry_key"] == "v1"
    assert pred["model_release_status"] == "validation_blocked_development_only"
    # Rule5: advisory-only, no classification, no actions.
    details = body["rule_5"]["details"]
    for key, want in AUTHORITY.items():
        assert details[key] is want, (key, details.get(key))
    assert details["guidance_status"] == "no_classification"
    assert not details.get("actions")
    compat = details["input_compatibility"]
    assert compat["physical_model_eligible"] is False
    assert compat["actuator_authorized"] is False
    # No fabricated diagnosis/healthy claim anywhere in the payload.
    flat = str(body).lower()
    assert '"diagnosis_confirmed": true' not in flat
    return pred


# --------------------------------------------------------------------------
# 6.2 finite partitions — serializable raw inconclusive labels (HTTP 200)
# --------------------------------------------------------------------------

@pytest.mark.parametrize(
    "case,raw_label,expected_raw",
    [
        ("missing_key", "__MISSING__", None),
        ("none", None, None),
        ("registered_valid_string", "Tomato___healthy", "Tomato___healthy"),
        ("frozen_sentinel", "Not Supported", "Not Supported"),
        ("empty_string", "", ""),
        ("unsupported_string", "Boogeyman", "Boogeyman"),
        ("integer", 42, 42),
        ("boolean", True, True),
        ("list", ["a", "b"], ["a", "b"]),
        ("mapping", {"x": 1}, {"x": 1}),
    ],
)
def test_f03_serializable_raw_label_partitions(monkeypatch, case, raw_label, expected_raw):
    raw = _inconclusive() if raw_label == "__MISSING__" else _inconclusive(predicted_class=raw_label)
    r = _post(monkeypatch, raw)
    assert r.status_code == 200, (case, r.status_code, r.text[:300])
    body = r.json()
    pred = _assert_safe_envelope(body)
    # Actual exposed raw field: passthrough provenance only.
    assert pred["raw_predicted_class"] == expected_raw, case
    # Serialization round-trip of the whole payload succeeded.
    assert body["image_validation"]["format"] == "JPEG"


def test_f03_non_finite_raw_label_fails_closed_500(monkeypatch):
    """NaN label reaches response serialization; allow_nan=False -> actual
    HTTP 500 (internal failure), never a fabricated 200/503-inconclusive."""
    r = _post(monkeypatch, _inconclusive(predicted_class=float("nan")))
    assert r.status_code == 500
    assert "Internal Server Error" in r.text
    # The failure is loud; no degraded-success body is present.
    assert "monitoring_partial" not in r.text


def test_f03_non_serializable_raw_label_fails_closed_500(monkeypatch):
    r = _post(monkeypatch, _inconclusive(predicted_class=object()))
    assert r.status_code == 500
    assert "Internal Server Error" in r.text
    assert "monitoring_partial" not in r.text


# --------------------------------------------------------------------------
# Raw confidence: intentionally discarded for inconclusive results
# --------------------------------------------------------------------------

@pytest.mark.parametrize("bad_conf", [float("nan"), "banana", -1, 10**9, None, True])
def test_f03_raw_confidence_is_discarded_not_invented(monkeypatch, bad_conf):
    r = _post(monkeypatch, _inconclusive(predicted_class=None, confidence=bad_conf))
    assert r.status_code == 200, r.text[:300]
    pred = _assert_safe_envelope(r.json())
    # No confidence requirement is invented: projection is always 0.0.
    assert pred["confidence"] == 0.0
    # And no raw_confidence field exists in the accepted contract at all.
    assert "raw_confidence" not in pred


# --------------------------------------------------------------------------
# Contract errors before the inconclusive branch (fail closed)
# --------------------------------------------------------------------------

def test_f03_wrong_model_version_is_503(monkeypatch):
    r = _post(monkeypatch, _inconclusive(model_version="tomato-model-v9.9.9"))
    assert r.status_code == 503
    assert r.json()["detail"] == "Model reported a different version than the registry"


def test_f03_missing_model_version_is_503(monkeypatch):
    r = _post(monkeypatch, {"status": "inconclusive", "predicted_class": None})
    assert r.status_code == 503
    assert r.json()["detail"] == "Model reported a different version than the registry"


def test_f03_invalid_status_is_503(monkeypatch):
    r = _post(monkeypatch, _inconclusive(status="mystery"))
    assert r.status_code == 503
    assert r.json()["detail"] == "Unexpected adapter status"


def test_f03_non_mapping_raw_is_503(monkeypatch):
    r = _post(monkeypatch, ["not", "a", "mapping"])
    assert r.status_code == 503
    assert r.json()["detail"] == "Adapter must return a dictionary"


# --------------------------------------------------------------------------
# Standalone vs integrated behavior (applicable workflow consumer)
# --------------------------------------------------------------------------

def _workflow_post(monkeypatch, raw):
    patch_adapters_predict(monkeypatch, raw)
    import json as _json

    from api.app import app as unified_app

    wf = TestClient(unified_app, raise_server_exceptions=False)
    return wf.post(
        "/api/v1/workflow/monitor",
        files={"file": ("leaf.jpg", RAW, "image/jpeg")},
        data={"request_json": _json.dumps({
            "environment": "greenhouse",
            "scenario": "monitor_existing_crop",
            "crop": "tomato",
            "stage": "vegetative",
            "farm": "a2cp02r1-f03",
            "plot": "plot-f03",
        })},
    )


def test_f03_integrated_serializable_malform_stays_advisory(monkeypatch):
    """Integrated: malformed-but-serializable raw provenance is carried as
    provenance only. The completed disease step may be labeled
    monitoring_with_disease_result (pre-existing accepted semantics for a
    completed step), but the payload itself must be an honest inconclusive
    result — never a fabricated classification or diagnosis."""
    r = _workflow_post(monkeypatch, _inconclusive(predicted_class={"x": 1}))
    assert r.status_code == 200, r.text[:400]
    body = r.json()
    dm = body.get("disease_monitoring") or {}
    pred = dm.get("prediction") or {}
    assert pred, sorted(body)
    assert pred["predicted_class"] is None
    assert pred["rule_label"] is None
    assert pred["confidence"] == 0.0
    assert pred["status"] == "inconclusive"
    assert pred["raw_predicted_class"] == {"x": 1}
    # No fabricated diagnosis/healthy claim anywhere in the workflow payload.
    flat = str(body).lower()
    assert '"diagnosis_confirmed": true' not in flat
    # If the step is labeled complete, the embedded result must stay
    # inconclusive (as asserted above) — never a classified substitute.
    if body["status"] == "monitoring_with_disease_result":
        assert pred["status"] == "inconclusive"
    # Rule5 authority inside the disease step remains advisory-only.
    r5 = dm.get("rule5_guidance") or {}
    details = r5.get("details") or {}
    if details:
        assert details.get("automatic_treatment") is False
        assert details.get("guidance_status") == "no_classification"
        assert not details.get("actions")


def test_f03_integrated_non_serializable_fails_closed_500(monkeypatch):
    r = _workflow_post(monkeypatch, _inconclusive(predicted_class=object()))
    assert r.status_code == 500
    assert "monitoring_partial_disease_unavailable" not in r.text


# --------------------------------------------------------------------------
# Sentinel semantics preserved (frozen cucumber 'Not Supported')
# --------------------------------------------------------------------------

def test_f03_cucumber_frozen_sentinel_semantics_unchanged(monkeypatch):
    from agrisense.registry import read_registry as _rr

    entry = _rr()["models"]["cucumber"]["v1"]
    patch_adapters_predict(monkeypatch, {
        "status": "inconclusive",
        "model_version": entry["version"],
        "predicted_class": "Not Supported",
        "confidence": 0.0,
    })
    r = client.post(
        "/api/v1/disease/predict",
        data={"crop_type": "cucumber", "setting": "greenhouse", "stage": "vegetative"},
        files={"file": ("leaf.jpg", RAW, "image/jpeg")},
    )
    assert r.status_code == 200, r.text[:300]
    body = r.json()
    pred = body["prediction"]
    assert pred["predicted_class"] is None
    assert pred["raw_predicted_class"] == "Not Supported"   # sentinel preserved
    assert pred["confidence"] == 0.0
    details = body["rule_5"]["details"]
    assert details["guidance_status"] == "no_classification"
    assert details["automatic_treatment"] is False
