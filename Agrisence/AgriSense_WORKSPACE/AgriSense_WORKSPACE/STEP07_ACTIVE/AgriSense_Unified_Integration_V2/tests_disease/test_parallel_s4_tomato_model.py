"""A2 CP02 — C3 tomato real inference + model fault injection (A2-03; new).

REAL tests load the actual registered tomato checkpoint (no mocks).
FAULT tests replace only the model-execution boundary with deterministic
faulty outputs; adapters.predict validation and the route error mapping are
the real consumer code under test.

Import order matters (documented M3-B hazard): torch before tensorflow.
"""
from __future__ import annotations

import torch  # noqa: F401  (must precede any tensorflow import)

import json
import math

import pytest
from fastapi.testclient import TestClient

import agrisense.registry as registry
from agrisense.adapters import ModelUnavailable, normalize_rule_class, predict
from agrisense.api import app as disease_app
from agrisense.images import read_upload

from tests_disease.parallel_s4.helpers import (
    SYNTHETIC_JPEG_BYTES,
    SYNTHETIC_JPEG_SHA256,
    patch_adapters_predict,
    sha256_bytes,
    sha256_file,
    synthetic_leaf_jpeg,
)

client = TestClient(disease_app)

EXPECTED_TOMATO_MODEL_VERSION = "tomato-model-v1.0.0-integration"
EXPECTED_TOMATO_CLASSES = [
    "Tomato___Bacterial_spot",
    "Tomato___Early_blight",
    "Tomato___Late_blight",
    "Tomato___Leaf_Mold",
    "Tomato___Septoria_leaf_spot",
    "Tomato___Spider_mites Two-spotted_spider_mite",
    "Tomato___Target_Spot",
    "Tomato___Tomato_Yellow_Leaf_Curl_Virus",
    "Tomato___Tomato_mosaic_virus",
    "Tomato___healthy",
]
EXPECTED_RULE_LABELS = {normalize_rule_class("tomato", c) for c in EXPECTED_TOMATO_CLASSES}
EXPECTED_WEIGHTS_SHA = "b5c498e22a2162f6a6ba84e45a7747426f65f1181325594dc771f0a9fa1184c7"


def _entry():
    return registry.read_registry()["models"]["tomato"]["v1"]


def _authority_from_details(r5: dict) -> dict:
    details = r5["details"]
    for key in (
        "automatic_treatment",
        "guidance_only_no_actuation",
        "diagnosis_confirmed",
        "agronomist_approved",
    ):
        assert key in details, key
    assert details["automatic_treatment"] is False
    assert details["guidance_only_no_actuation"] is True
    assert details["diagnosis_confirmed"] is False
    assert details["agronomist_approved"] is False
    compat = details["input_compatibility"]
    assert compat["physical_model_eligible"] is False
    assert compat["actuator_authorized"] is False
    return details


# --------------------------------------------------------------------------
# Registry / pre-load identity (A2-03.a)
# --------------------------------------------------------------------------

def test_registry_tomato_contract_and_preload_sha():
    data = registry.read_registry()
    assert data["active"]["tomato"] == "v1"
    entry = data["models"]["tomato"]["v1"]
    assert entry["version"] == EXPECTED_TOMATO_MODEL_VERSION
    assert entry["adapter_type"] == "tomato_efficientnet_b0"
    assert entry["confidence_unit"] == "probability"
    assert entry["classes"] == EXPECTED_TOMATO_CLASSES
    assert entry["release_status"] == "validation_blocked_development_only"
    assert entry["weights_sha256"] == EXPECTED_WEIGHTS_SHA
    # Class order provenance: class_names.json must match the declared order.
    names = json.loads(
        (registry.ROOT / entry["class_names"]).read_text(encoding="utf-8-sig")
    )
    assert names == EXPECTED_TOMATO_CLASSES
    # Pre-load guarantee: the on-disk checkpoint already matches the pinned
    # digest before any adapter/model load occurs.
    assert sha256_file(registry.ROOT / entry["weights"]) == EXPECTED_WEIGHTS_SHA
    resolved = registry.ensure_artifact(entry["weights"], EXPECTED_WEIGHTS_SHA)
    assert sha256_file(resolved) == EXPECTED_WEIGHTS_SHA


# --------------------------------------------------------------------------
# REAL inference (A2-03.b / A2-03.c)
# --------------------------------------------------------------------------

def test_real_direct_prediction_contract():
    image, info = read_upload(synthetic_leaf_jpeg())
    assert info["format"] == "JPEG"
    result = predict("tomato", image)
    assert result["status"] == "classified"
    assert result["predicted_class"] in EXPECTED_TOMATO_CLASSES
    assert result["rule_label"] in EXPECTED_RULE_LABELS
    assert result["rule_label"] == normalize_rule_class("tomato", result["predicted_class"])
    conf = result["confidence"]
    assert isinstance(conf, float) and math.isfinite(conf)
    assert 0.0 <= conf <= 1.0                      # probability scale
    assert conf == round(conf, 6)
    assert result["model_version"] == EXPECTED_TOMATO_MODEL_VERSION
    assert result["model_registry_key"] == "v1"
    assert result["model_release_status"] == "validation_blocked_development_only"
    assert result["raw_status"] == "accepted"      # tomato adapter status
    assert result["raw_predicted_class"] == result["predicted_class"]


def test_real_route_prediction_envelope():
    raw = synthetic_leaf_jpeg()
    assert sha256_bytes(raw) == SYNTHETIC_JPEG_SHA256
    assert len(raw) == SYNTHETIC_JPEG_BYTES
    r = client.post(
        "/api/v1/disease/predict",
        data={"crop_type": "tomato"},
        files={"file": ("leaf.jpg", raw, "image/jpeg")},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert set(body) == {"prediction", "image_validation", "rule_5", "limitations"}
    pred = body["prediction"]
    assert pred["predicted_class"] in EXPECTED_TOMATO_CLASSES
    assert pred["model_version"] == EXPECTED_TOMATO_MODEL_VERSION
    assert pred["model_registry_key"] == "v1"
    assert pred["model_release_status"] == "validation_blocked_development_only"
    assert 0.0 <= pred["confidence"] <= 1.0
    iv = body["image_validation"]
    assert iv["format"] == "JPEG" and iv["valid"] is True
    assert iv["original_width"] == 1400 and iv["original_height"] == 900
    r5 = body["rule_5"]
    details = _authority_from_details(r5)
    assert details["model_version"] == EXPECTED_TOMATO_MODEL_VERSION
    # Synthetic green fixture typically lands below the 0.60 threshold ->
    # inconclusive guidance; the ladder value must still be a legal state.
    assert details["guidance_status"] in (
        "no_classification",
        "inconclusive",
        "not_mapped",
        "provisional_unreviewed",
        "requires_expert_review",
        "available",
    )
    if "guidance_reviewed" in details:
        assert details["guidance_reviewed"] is not True
    assert len(body["limitations"]) == 4
    for limit in body["limitations"]:
        assert isinstance(limit, str) and limit
    # Image receipt is never presented as evidence of disease or treatment.
    assert "not a confirmed diagnosis" in body["limitations"][0]


# --------------------------------------------------------------------------
# No fallback (A2-03.a negatives)
# --------------------------------------------------------------------------

def test_unsupported_crop_fails_closed_422():
    r = client.post(
        "/api/v1/disease/predict",
        data={"crop_type": "potato"},
        files={"file": ("leaf.jpg", synthetic_leaf_jpeg(), "image/jpeg")},
    )
    assert r.status_code == 422
    assert "crop_type must be cucumber or tomato" in r.json()["detail"]


def test_unknown_model_version_fails_closed_422():
    r = client.post(
        "/api/v1/disease/predict",
        data={"crop_type": "tomato", "model_version": "v99"},
        files={"file": ("leaf.jpg", synthetic_leaf_jpeg(), "image/jpeg")},
    )
    assert r.status_code == 422
    assert "Unknown model version" in r.json()["detail"]


def test_invalid_setting_fails_closed_422():
    r = client.post(
        "/api/v1/disease/predict",
        data={"crop_type": "tomato", "setting": "space_station"},
        files={"file": ("leaf.jpg", synthetic_leaf_jpeg(), "image/jpeg")},
    )
    assert r.status_code == 422
    assert "setting must be greenhouse or open_field" in r.json()["detail"]


def test_missing_setting_defaults_to_greenhouse():
    """Form default: setting is optional; omitted -> greenhouse (200)."""
    r = client.post(
        "/api/v1/disease/predict",
        data={"crop_type": "tomato"},
        files={"file": ("leaf.jpg", synthetic_leaf_jpeg(), "image/jpeg")},
    )
    assert r.status_code == 200, r.text
    # Default greenhouse reaches guidance (provisional advisory).
    assert r.json()["rule_5"]["details"]["guidance_status"] in (
        "no_classification",
        "inconclusive",
        "not_mapped",
        "provisional_unreviewed",
        "requires_expert_review",
        "available",
    )


# --------------------------------------------------------------------------
# Model fault injection (seam: model execution only; consumer validation real)
# --------------------------------------------------------------------------

def _fault_post(raw):
    def _run(monkeypatch):
        patch_adapters_predict(monkeypatch, raw)
        return client.post(
            "/api/v1/disease/predict",
            data={"crop_type": "tomato"},
            files={"file": ("leaf.jpg", synthetic_leaf_jpeg(), "image/jpeg")},
        )

    return _run


def test_fault_wrong_model_version_is_503(monkeypatch):
    r = _fault_post(
        {
            "status": "classified",
            "model_version": "tomato-model-v9.9.9",
            "predicted_class": "Tomato___healthy",
            "confidence": 0.9,
        }
    )(monkeypatch)
    assert r.status_code == 503
    assert r.json()["detail"] == "Model reported a different version than the registry"


def test_fault_invalid_status_is_503(monkeypatch):
    r = _fault_post(
        {
            "status": "rejected",
            "model_version": EXPECTED_TOMATO_MODEL_VERSION,
            "predicted_class": "Tomato___healthy",
            "confidence": 0.9,
        }
    )(monkeypatch)
    assert r.status_code == 503
    assert r.json()["detail"] == "Unexpected adapter status"


def test_fault_unknown_class_is_503(monkeypatch):
    r = _fault_post(
        {
            "status": "classified",
            "model_version": EXPECTED_TOMATO_MODEL_VERSION,
            "predicted_class": "Tomato___NotARealClass",
            "confidence": 0.9,
        }
    )(monkeypatch)
    assert r.status_code == 503
    assert "Unexpected tomato prediction class" in r.json()["detail"]


def test_fault_nan_confidence_is_503(monkeypatch):
    r = _fault_post(
        {
            "status": "classified",
            "model_version": EXPECTED_TOMATO_MODEL_VERSION,
            "predicted_class": "Tomato___healthy",
            "confidence": float("nan"),
        }
    )(monkeypatch)
    assert r.status_code == 503
    assert r.json()["detail"] == "Invalid model confidence"


def test_fault_out_of_range_probability_is_503(monkeypatch):
    r = _fault_post(
        {
            "status": "classified",
            "model_version": EXPECTED_TOMATO_MODEL_VERSION,
            "predicted_class": "Tomato___healthy",
            "confidence": 1.5,
        }
    )(monkeypatch)
    assert r.status_code == 503
    assert r.json()["detail"] == "Confidence out of range"


def test_fault_bool_confidence_is_503(monkeypatch):
    r = _fault_post(
        {
            "status": "classified",
            "model_version": EXPECTED_TOMATO_MODEL_VERSION,
            "predicted_class": "Tomato___healthy",
            "confidence": True,
        }
    )(monkeypatch)
    assert r.status_code == 503
    assert r.json()["detail"] == "Invalid model confidence"


def test_fault_non_mapping_output_is_503(monkeypatch):
    r = _fault_post(["not", "a", "mapping"])(monkeypatch)
    assert r.status_code == 503
    assert r.json()["detail"] == "Adapter must return a dictionary"


def test_fault_missing_unavailable_is_typed_503(monkeypatch):
    r = _fault_post(
        ModelUnavailable("ultralytics is required for the hybrid cucumber model")
    )(monkeypatch)
    assert r.status_code == 503
    # DiseaseComponentUnavailable is an HTTPException subclass; detail carries
    # the exact unavailable reason.
    assert r.json()["detail"] == "ultralytics is required for the hybrid cucumber model"


def test_fault_missing_weights_digest_is_503(monkeypatch, tmp_path):
    """Registry digest mismatch at adapter construction (sandbox registry,
    real ensure_artifact, no production file touched)."""
    from tests_disease.parallel_s4.helpers import sandbox_model_registry

    entry = _entry()
    sandbox_model_registry(tmp_path, monkeypatch, extra_files=[entry["weights"]])
    data = registry.read_registry()
    data["models"]["tomato"]["v1"]["weights_sha256"] = "0" * 64
    registry.REGISTRY_PATH.write_text(json.dumps(data), encoding="utf-8")
    r = client.post(
        "/api/v1/disease/predict",
        data={"crop_type": "tomato"},
        files={"file": ("leaf.jpg", synthetic_leaf_jpeg(), "image/jpeg")},
    )
    assert r.status_code == 503
    assert "Artifact SHA-256 mismatch" in r.json()["detail"]
    assert entry["weights"] in r.json()["detail"]
