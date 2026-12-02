"""A2-CP02-R1 / A2-R02 / A2-R2-C — S4-F03 malformed inconclusive partitions.

Contract derived from actual source (agrisense/adapters.py::predict) after
the authorized R2-C raw-provenance correction:
  - raw mapping type, status membership and model_version equality are
    validated BEFORE the inconclusive branch (wrong/missing version and
    invalid status fail closed as PredictionContractError -> route 503).
  - the inconclusive branch validates the exposed raw label BEFORE
    serialization: permitted raw = missing key, None, a string registered
    for the selected model, or the frozen cucumber 'Not Supported' sentinel
    (only when the selected entry's adapter_type and registered
    implementation define it).  Unsupported strings, empty strings, ints,
    bools, lists, dicts, non-finite and non-serializable values raise
    PredictionContractError -> HTTP 503 standalone AND integrated (no
    degradation of contract errors, no coercion, no silent None).
  - the inconclusive projection always returns:
      predicted_class=None, rule_label=None, confidence=0.0, status='inconclusive'
      raw_status, model_version, model_registry_key, model_release_status
      (+ raw_predicted_class only for permitted raw values)
  - raw confidence is intentionally DISCARDED for inconclusive results
    (no confidence requirement is invented for it).
  - safety-relevant fields are the normalized ones, which Rule5 consumes.

Historical note: R1 observed HTTP 200 with raw passthrough (serializable
malform) and HTTP 500 (non-serializable) — those runs remain historical
facts; this file asserts the R2-C corrected behavior and does not
re-attribute historical results to the new source.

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


# -------------------------------------------------------------------------- #
# 6.2 permitted partitions — valid raw inconclusive labels (HTTP 200)
# -------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    "case,raw_label,expected_raw",
    [
        ("missing_key", "__MISSING__", None),
        ("none", None, None),
        ("registered_valid_string", "Tomato___healthy", "Tomato___healthy"),
    ],
)
def test_f03_permitted_raw_label_partitions(monkeypatch, case, raw_label, expected_raw):
    raw = _inconclusive() if raw_label == "__MISSING__" else _inconclusive(predicted_class=raw_label)
    r = _post(monkeypatch, raw)
    assert r.status_code == 200, (case, r.status_code, r.text[:300])
    body = r.json()
    pred = _assert_safe_envelope(body)
    # Actual exposed raw field: permitted provenance passthrough only.
    assert pred["raw_predicted_class"] == expected_raw, case
    # Serialization round-trip of the whole payload succeeded.
    assert body["image_validation"]["format"] == "JPEG"


# -------------------------------------------------------------------------- #
# R2-C rejected partitions — PredictionContractError BEFORE serialization
# -------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    "case,raw_label,expected_detail",
    [
        ("empty_string", "", "Unsupported raw predicted_class for inconclusive result"),
        ("unsupported_string", "Boogeyman", "Unsupported raw predicted_class for inconclusive result"),
        ("integer", 42, "Invalid model predicted_class for inconclusive result"),
        ("boolean", True, "Invalid model predicted_class for inconclusive result"),
        ("list", ["a", "b"], "Invalid model predicted_class for inconclusive result"),
        ("mapping", {"x": 1}, "Invalid model predicted_class for inconclusive result"),
        ("nonfinite", float("nan"), "Invalid model predicted_class for inconclusive result"),
        ("nonserializable", object(), "Invalid model predicted_class for inconclusive result"),
    ],
)
def test_f03_malformed_raw_label_fails_closed_503(monkeypatch, case, raw_label, expected_detail):
    r = _post(monkeypatch, _inconclusive(predicted_class=raw_label))
    assert r.status_code == 503, (case, r.status_code, r.text[:300])
    detail = r.json()["detail"]
    assert detail == expected_detail, (case, detail)
    # Never a fabricated 200 inconclusive and never an internal 500.
    assert "monitoring_partial" not in r.text
    assert "Internal Server Error" not in r.text


def test_f03_non_finite_raw_label_fails_closed_503(monkeypatch):
    """R2-C: NaN is rejected by the contract gate (type check before any
    membership test) -> HTTP 503, never HTTP 500 serialization noise and
    never a fabricated 200."""
    r = _post(monkeypatch, _inconclusive(predicted_class=float("nan")))
    assert r.status_code == 503
    assert r.json()["detail"] == "Invalid model predicted_class for inconclusive result"
    assert "monitoring_partial" not in r.text


def test_f03_non_serializable_raw_label_fails_closed_503(monkeypatch):
    r = _post(monkeypatch, _inconclusive(predicted_class=object()))
    assert r.status_code == 503
    assert r.json()["detail"] == "Invalid model predicted_class for inconclusive result"
    assert "monitoring_partial" not in r.text


# -------------------------------------------------------------------------- #
# Raw confidence: intentionally discarded for inconclusive results
# -------------------------------------------------------------------------- #

@pytest.mark.parametrize("bad_conf", [float("nan"), "banana", -1, 10**9, None, True])
def test_f03_raw_confidence_is_discarded_not_invented(monkeypatch, bad_conf):
    r = _post(monkeypatch, _inconclusive(predicted_class=None, confidence=bad_conf))
    assert r.status_code == 200, r.text[:300]
    pred = _assert_safe_envelope(r.json())
    # No confidence requirement is invented: projection is always 0.0.
    assert pred["confidence"] == 0.0
    # And no raw_confidence field exists in the accepted contract at all.
    assert "raw_confidence" not in pred


# -------------------------------------------------------------------------- #
# Contract errors before the inconclusive branch (fail closed)
# -------------------------------------------------------------------------- #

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


# -------------------------------------------------------------------------- #
# Standalone vs integrated behavior (applicable workflow consumer)
# -------------------------------------------------------------------------- #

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


def test_f03_integrated_malformed_serializable_fails_closed_503(monkeypatch):
    """R2-C integrated: contract errors are NOT degraded — malformed raw
    provenance raises PredictionContractError which the workflow re-raises
    as HTTP 503 (never monitoring_partial, never a 200 with raw exposure)."""
    r = _workflow_post(monkeypatch, _inconclusive(predicted_class={"x": 1}))
    assert r.status_code == 503, r.text[:400]
    detail = r.json()["detail"]
    assert detail == "Invalid model predicted_class for inconclusive result"
    assert "monitoring_partial_disease_unavailable" not in r.text
    assert "monitoring_with_disease_result" not in r.text


def test_f03_integrated_non_serializable_fails_closed_503(monkeypatch):
    r = _workflow_post(monkeypatch, _inconclusive(predicted_class=object()))
    assert r.status_code == 503
    assert r.json()["detail"] == "Invalid model predicted_class for inconclusive result"
    assert "monitoring_partial_disease_unavailable" not in r.text


def test_f03_integrated_permitted_none_stays_advisory(monkeypatch):
    """R3-F: the legacy integrated permitted-raw test now asserts the
    mandatory safety properties UNCONDITIONALLY at the actual successful
    envelope location ``body["disease_monitoring"]["rule_5"]["details"]``
    (reusing the mandatory R2-D assertion helper) — no optional if-details
    condition may establish a mandatory safety property."""
    from tests_disease.test_parallel_s4_rule5_guidance import (
        _assert_integrated_rule5,
    )

    r = _workflow_post(monkeypatch, _inconclusive(predicted_class=None))
    assert r.status_code == 200, r.text[:400]
    body = r.json()
    assert body["status"] == "monitoring_with_disease_result"
    dm = body["disease_monitoring"]
    # Valid inconclusive normalized result at the actual structured location.
    pred = dm["prediction"]
    assert pred["predicted_class"] is None
    assert pred["rule_label"] is None
    assert pred["confidence"] == 0.0
    assert pred["status"] == "inconclusive"
    assert pred["raw_predicted_class"] is None
    # Actual model/version provenance.
    assert pred["model_version"] == V
    assert pred["model_registry_key"] == "v1"
    assert pred["model_release_status"] == "validation_blocked_development_only"
    # Mandatory Rule5 safety properties (unconditional, all six flags).
    details = _assert_integrated_rule5(body)
    assert details["guidance_status"] == "no_classification"
    assert not details.get("actions")
    assert details["diagnosis_confirmed"] is False
    assert details["automatic_treatment"] is False
    # No fabricated healthy classification anywhere in the payload.
    assert details.get("result_type") != "healthy"
    flat = str(body).lower()
    assert '"diagnosis_confirmed": true' not in flat
    assert '"automatic_treatment": true' not in flat
    # Advisory-only authority: no physical model eligibility, no actuation.
    compat = details["input_compatibility"]
    assert compat["physical_model_eligible"] is False
    assert compat["actuator_authorized"] is False


# -------------------------------------------------------------------------- #
# Sentinel semantics: cucumber only, derived from registry/implementation
# -------------------------------------------------------------------------- #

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


def test_f03_tomato_rejects_cucumber_sentinel(monkeypatch):
    """The 'Not Supported' sentinel is NOT accepted indiscriminately: the
    selected tomato entry does not define it -> PredictionContractError."""
    r = _post(monkeypatch, _inconclusive(predicted_class="Not Supported"))
    assert r.status_code == 503
    assert r.json()["detail"] == "Unsupported raw predicted_class for inconclusive result"


def test_f03_cucumber_rejects_unsupported_string(monkeypatch):
    from agrisense.registry import read_registry as _rr

    entry = _rr()["models"]["cucumber"]["v1"]
    patch_adapters_predict(monkeypatch, {
        "status": "inconclusive",
        "model_version": entry["version"],
        "predicted_class": "Boogeyman",
        "confidence": 0.0,
    })
    r = client.post(
        "/api/v1/disease/predict",
        data={"crop_type": "cucumber", "setting": "greenhouse", "stage": "vegetative"},
        files={"file": ("leaf.jpg", RAW, "image/jpeg")},
    )
    assert r.status_code == 503
    assert r.json()["detail"] == "Unsupported raw predicted_class for inconclusive result"
