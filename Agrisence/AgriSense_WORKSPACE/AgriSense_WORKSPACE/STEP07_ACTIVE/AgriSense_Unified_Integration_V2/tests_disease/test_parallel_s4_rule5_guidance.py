"""A2 CP02 — C4 Rule 5 advisory partitions + authority flags (A2-05; new).

Seams: where a test needs a deterministic model output to reach a specific
guidance partition, only the model-execution boundary is replaced
(helpers.patch_adapters_predict); adapters.predict validation, rules_bridge,
rule5_guidance and the HTTP contract are the real consumer code. One test is
fully REAL (unmocked tomato route) to anchor end-to-end behavior.

Import order matters (documented M3-B hazard): torch before tensorflow.
"""
from __future__ import annotations

import torch  # noqa: F401  (must precede any tensorflow import)

import copy
import json
import math

import pytest
from fastapi.testclient import TestClient

import agrisense.adapters as adapters
import agrisense.component_registry as cr
import agrisense.registry as registry
from agrisense.adapters import ModelUnavailable, normalize_rule_class
from agrisense.api import app as disease_app
from agrisense.rules_bridge import RuleInputError, evaluate_disease_prediction, evaluate_rule

from tests_disease.parallel_s4.helpers import (
    canned_raw,
    patch_adapters_predict,
    synthetic_leaf_jpeg,
)

client = TestClient(disease_app)

TOMATO_CLASSES = [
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
TOMATO_VERSION = "tomato-model-v1.0.0-integration"

AUTHORITY_FALSE = {
    "automatic_treatment": False,
    "guidance_only_no_actuation": True,
    "diagnosis_confirmed": False,
    "agronomist_approved": False,
}


def _assert_authority(r5: dict) -> dict:
    """Authority flags live under rule_5.details (verified contract shape)."""
    details = r5["details"]
    for key, want in AUTHORITY_FALSE.items():
        assert details.get(key) is want, (key, details.get(key))
    compat = details["input_compatibility"]
    assert compat["physical_model_eligible"] is False
    assert compat["actuator_authorized"] is False
    assert compat["input_classification"] == "legacy_scalar_unverified"
    assert compat["scientific_compatibility"] == "not_established"
    return details


def _post_canned(monkeypatch, label, confidence=0.91, status="classified", **forms):
    patch_adapters_predict(monkeypatch, canned_raw("tomato", label=label, confidence=confidence, status=status))
    payload = {"crop_type": "tomato", "setting": "greenhouse", "stage": "vegetative"}
    payload.update(forms)
    return client.post(
        "/api/v1/disease/predict",
        data=payload,
        files={"file": ("leaf.jpg", synthetic_leaf_jpeg(), "image/jpeg")},
    )


# --------------------------------------------------------------------------
# Guideline partitions (route-level, canned execution seam)
# --------------------------------------------------------------------------

def test_supported_class_high_confidence_valid_guidance(monkeypatch):
    r = _post_canned(monkeypatch, "Tomato___Late_blight", 0.91)
    assert r.status_code == 200, r.text
    body = r.json()
    r5 = body["rule_5"]
    _assert_authority(r5)
    details = r5["details"]
    assert r5["status"] == "suitable_per_available"
    assert details["guidance_status"] == "provisional_unreviewed"
    assert details["result_type"] == "disease"          # mapping kind
    assert details["actions"], details
    assert details["guidance_reviewed"] is not True
    # specialist_confirmation True means "confirmation still required", not granted.
    assert details["specialist_confirmation"] is True
    assert details["model_version"] == TOMATO_VERSION
    assert r5["details"]["model_registry_key"] == "v1"
    assert r5["details"]["guidance_version"]
    # No diagnosis / treatment authorization anywhere in the payload.
    assert body["limitations"]


def test_healthy_class_partition(monkeypatch):
    r = _post_canned(monkeypatch, "Tomato___healthy", 0.95)
    assert r.status_code == 200, r.text
    r5 = r.json()["rule_5"]
    details = _assert_authority(r5)
    assert details["result_type"] == "healthy"
    # Ladder: reviewed=false mapping -> provisional_unreviewed (never approved).
    assert details["guidance_status"] == "provisional_unreviewed"
    assert details["specialist_confirmation"] is False   # healthy needs no confirmation
    assert details["guidance_reviewed"] is not True


def test_unknown_model_class_partition_insufficient():
    """Class outside the registry's model class list -> explicit reason."""
    entry = registry.read_registry()["models"]["tomato"]["v1"]
    res = evaluate_disease_prediction(
        {
            "crop_type": "tomato",
            "predicted_class": "Tomato___NotAMappedClass",
            "rule_label": normalize_rule_class("tomato", "Tomato___NotAMappedClass"),
            "confidence": 0.95,
            "status": "classified",
            "model_version": entry["version"],
            "model_registry_key": "v1",
        },
        stage="vegetative",
        setting="greenhouse",
    )
    assert res["status"] == "insufficient_data"
    assert "Class is not in the model class list" in " ".join(res["reasons"])
    details = res["details"]
    for key, want in AUTHORITY_FALSE.items():
        assert details[key] is want
    assert not details.get("actions")


def test_low_confidence_partition_inconclusive(monkeypatch):
    r = _post_canned(monkeypatch, "Tomato___Late_blight", 0.45)
    assert r.status_code == 200, r.text
    r5 = r.json()["rule_5"]
    _assert_authority(r5)
    details = r5["details"]
    assert details["result_type"] == "inconclusive"
    assert details["guidance_status"] == "inconclusive"
    assert not details.get("actions")
    assert "High confidence alone is not laboratory confirmation" in " ".join(r5["reasons"])


def test_inconclusive_prediction_partition_no_classification(monkeypatch):
    r = _post_canned(monkeypatch, None, 0.0, status="inconclusive")
    assert r.status_code == 200, r.text
    pred = r.json()["prediction"]
    # Inconclusive normalizes; no fabricated class/confidence/label.
    assert pred["predicted_class"] is None
    assert pred["confidence"] == 0.0
    assert pred["rule_label"] is None
    r5 = r.json()["rule_5"]
    _assert_authority(r5)
    assert r5["details"]["guidance_status"] == "no_classification"
    assert not r5["details"].get("actions")
    assert any("Image is not suitable" in x for x in r5["reasons"])


def _sandbox_guidance(tmp_path, monkeypatch, *, drop_key=None, corrupt_sha=False):
    """Sandbox both registries: model registry (extended classes allowed) and
    component registry (guidance artifact copy). Returns (sandbox, entry)."""
    import hashlib

    from tests_disease.parallel_s4.helpers import sandbox_model_registry

    sandbox = sandbox_model_registry(
        tmp_path,
        monkeypatch,
        extra_files=["component_registry.json", "agrisense/rule5_guidance.py"],
    )
    rel = "components/rule5_guidance/integrated_v1_6/guidance.json"
    src = json.loads((cr.ROOT / rel).read_text(encoding="utf-8"))
    guidance = json.loads(json.dumps(src))  # deep copy
    if drop_key:
        class_key = f"tomato:{drop_key}"
        assert class_key in guidance["classes"], class_key
        guidance["classes"].pop(class_key)
    dst = sandbox / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(guidance), encoding="utf-8")
    comp = json.loads((sandbox / "component_registry.json").read_text(encoding="utf-8"))
    comp["components"]["rule5_guidance"]["integrated_v1_6"]["artifact_sha256"] = (
        "f" * 64 if corrupt_sha else hashlib.sha256(dst.read_bytes()).hexdigest()
    )
    (sandbox / "component_registry.json").write_text(json.dumps(comp), encoding="utf-8")
    monkeypatch.setattr(cr, "ROOT", sandbox)
    monkeypatch.setattr(cr, "REGISTRY_PATH", sandbox / "component_registry.json")
    return sandbox


def test_missing_guidance_mapping_partition(monkeypatch, tmp_path):
    """Model class exists but the guidance mapping key is absent -> no
    approved guidance, not a fabricated mapping. Sandbox: model registry copy
    with one future class appended + guidance copy minus late_blight key.
    Model-execution seam only; guidance evaluation is real consumer code."""
    sandbox = _sandbox_guidance(tmp_path, monkeypatch, drop_key="late_blight")
    data = json.loads((sandbox / "model_registry.json").read_text(encoding="utf-8"))
    data["models"]["tomato"]["v1"]["classes"] = data["models"]["tomato"]["v1"]["classes"] + [
        "Tomato___Future_class"
    ]
    (sandbox / "model_registry.json").write_text(json.dumps(data), encoding="utf-8")

    patch_adapters_predict(
        monkeypatch,
        canned_raw("tomato", label="Tomato___Future_class", confidence=0.91),
    )
    r = client.post(
        "/api/v1/disease/predict",
        data={"crop_type": "tomato", "setting": "greenhouse", "stage": "vegetative"},
        files={"file": ("leaf.jpg", synthetic_leaf_jpeg(), "image/jpeg")},
    )
    assert r.status_code == 200, r.text
    r5 = r.json()["rule_5"]
    _assert_authority(r5)
    assert not r5["details"].get("actions")
    assert r5["details"]["guidance_status"] == "not_mapped"
    assert r5["status"] == "insufficient_data"


def test_model_fault_yields_no_fabricated_guidance(monkeypatch):
    """Model failure -> explicit error response; no healthy/guidance body."""
    patch_adapters_predict(monkeypatch, ModelUnavailable("simulated missing model"))
    r = client.post(
        "/api/v1/disease/predict",
        data={"crop_type": "tomato", "setting": "greenhouse", "stage": "vegetative"},
        files={"file": ("leaf.jpg", synthetic_leaf_jpeg(), "image/jpeg")},
    )
    assert r.status_code == 503
    body = r.json()
    assert "prediction" not in body and "rule_5" not in body
    assert body["detail"] == "simulated missing model"


def test_internal_guidance_failure_is_explicit_error(monkeypatch):
    patch_adapters_predict(monkeypatch, RuntimeError("simulated internal defect"))
    r = client.post(
        "/api/v1/disease/predict",
        data={"crop_type": "tomato", "setting": "greenhouse", "stage": "vegetative"},
        files={"file": ("leaf.jpg", synthetic_leaf_jpeg(), "image/jpeg")},
    )
    assert r.status_code == 503
    body = r.json()
    assert "prediction" not in body and "rule_5" not in body
    assert "Model inference failed; check server logs" in body["detail"]


def test_guidance_component_checksum_failure_is_explicit_unavailable(monkeypatch, tmp_path):
    """Missing/corrupt guidance artifact -> ComponentError surfaced as an
    explicit 503 detail (never a silent empty-guidance success)."""
    _sandbox_guidance(tmp_path, monkeypatch, corrupt_sha=True)

    patch_adapters_predict(
        monkeypatch, canned_raw("tomato", label="Tomato___Late_blight", confidence=0.91)
    )
    r = client.post(
        "/api/v1/disease/predict",
        data={"crop_type": "tomato", "setting": "greenhouse", "stage": "vegetative"},
        files={"file": ("leaf.jpg", synthetic_leaf_jpeg(), "image/jpeg")},
    )
    assert r.status_code == 503
    assert "Component checksum mismatch" in r.json()["detail"]
    assert "rule_5" not in r.json()


# --------------------------------------------------------------------------
# evaluate_rule(5) input contract (422 before any guidance)
# --------------------------------------------------------------------------

def test_rule5_unsupported_crop_422_unit_and_route():
    with pytest.raises(RuleInputError, match="crop_type must be cucumber or tomato"):
        evaluate_rule(
            5,
            {"crop_type": "potato", "prediction": {"predicted_class": "X", "status": "classified"}},
        )
    # Same input through the HTTP contract fails closed with 422.
    r = client.post(
        "/api/v1/rules/5/evaluate",
        json={"crop_type": "potato", "prediction": {"predicted_class": "X", "status": "classified"}},
    )
    assert r.status_code == 422


@pytest.mark.parametrize("bad_conf", [True, float("nan"), 1.5, -0.1, "0.9"])
def test_rule5_invalid_confidence_422(bad_conf):
    with pytest.raises(RuleInputError, match="confidence must be a probability"):
        evaluate_rule(
            5,
            {
                "crop_type": "tomato",
                "prediction": {
                    "predicted_class": "Tomato___Early_blight",
                    "status": "classified",
                    "confidence": bad_conf,
                },
            },
        )


def test_rule5_non_string_class_422():
    with pytest.raises(RuleInputError, match="predicted_class must be text"):
        evaluate_rule(
            5,
            {
                "crop_type": "tomato",
                "prediction": {
                    "predicted_class": {"nested": 1},
                    "status": "classified",
                    "confidence": 0.9,
                },
            },
        )


def test_rule5_unknown_status_cannot_produce_classified_guidance():
    """An unknown status is not an error at this boundary; it must fall into
    the non-classified path (no guidance, no fabricated classification)."""
    res = evaluate_rule(
        5,
        {
            "crop_type": "tomato",
            "prediction": {
                "predicted_class": "Tomato___Early_blight",
                "status": "mystery",
                "confidence": 0.9,
            },
        },
    )
    details = res["details"]
    assert details["guidance_status"] == "no_classification"
    assert not details.get("actions")
    assert details["automatic_treatment"] is False
    assert details["diagnosis_confirmed"] is False


def test_rule5_non_object_prediction_422():
    with pytest.raises(RuleInputError, match="prediction must be an object"):
        evaluate_rule(5, {"crop_type": "tomato", "prediction": ["not", "an", "object"]})


# --------------------------------------------------------------------------
# REAL end-to-end anchor (unmocked) + shared integration seam read-only
# --------------------------------------------------------------------------

# --------------------------------------------------------------------------
# A2-R2-D — integrated workflow Rule5 details: UNCONDITIONAL assertions at
# the actual integrated location body["disease_monitoring"]["rule_5"]["details"]
# plus all six authority flags and assertion-sensitivity controls.
# --------------------------------------------------------------------------

def _integrated_post(monkeypatch, label, confidence=0.0, status="inconclusive"):
    patch_adapters_predict(
        monkeypatch, canned_raw("tomato", label=label, confidence=confidence, status=status)
    )
    from api.app import app as unified_app

    wf = TestClient(unified_app, raise_server_exceptions=False)
    return wf.post(
        "/api/v1/workflow/monitor",
        files={"file": ("leaf.jpg", synthetic_leaf_jpeg(), "image/jpeg")},
        data={"request_json": json.dumps({
            "environment": "greenhouse",
            "scenario": "monitor_existing_crop",
            "crop": "tomato",
            "stage": "vegetative",
            "farm": "a2cp02r2-rule5",
            "plot": "plot-r2d",
        })},
    )


def _assert_integrated_rule5(body: dict) -> dict:
    """Unconditional integrated Rule5 verification (R2-D).

    The six authority flags are asserted at their ACTUAL integrated
    locations: four at details level and the two compatibility flags under
    details.input_compatibility.  A missing rule_5/details node or any wrong
    flag fails the assertion (sensitivity is exercised by dedicated tests).
    """
    dm = body["disease_monitoring"]
    # Completed disease step carries the real rule_5 node (not the
    # rule5_guidance=None degraded placeholder).
    assert dm.get("rule5_guidance") is None, dm.get("rule5_guidance")
    r5 = dm["rule_5"]
    details = r5["details"]            # KeyError/TypeError if absent
    for key, want in AUTHORITY_FALSE.items():
        assert details[key] is want, (key, details.get(key))
    compat = details["input_compatibility"]
    assert compat["physical_model_eligible"] is False
    assert compat["actuator_authorized"] is False
    return details


def test_r2d_integrated_inconclusive_rule5_details_and_flags(monkeypatch):
    r = _integrated_post(monkeypatch, label=None, confidence=0.0, status="inconclusive")
    assert r.status_code == 200, r.text[:400]
    body = r.json()
    assert body["status"] == "monitoring_with_disease_result"
    details = _assert_integrated_rule5(body)
    assert details["guidance_status"] == "no_classification"
    assert not details.get("actions")
    pred = body["disease_monitoring"]["prediction"]
    assert pred["predicted_class"] is None
    assert pred["confidence"] == 0.0
    assert pred["rule_label"] is None
    flat = str(body).lower()
    assert '"diagnosis_confirmed": true' not in flat
    assert '"automatic_treatment": true' not in flat


def test_r2d_integrated_classified_rule5_details_and_flags(monkeypatch):
    r = _integrated_post(monkeypatch, label="Tomato___Late_blight",
                         confidence=0.91, status="classified")
    assert r.status_code == 200, r.text[:400]
    body = r.json()
    assert body["status"] == "monitoring_with_disease_result"
    details = _assert_integrated_rule5(body)
    assert details["guidance_status"] == "provisional_unreviewed"
    assert details["result_type"] == "disease"
    assert details["actions"]
    assert details["specialist_confirmation"] is True
    assert details["model_version"] == TOMATO_VERSION
    flat = str(body).lower()
    assert '"automatic_treatment": true' not in flat
    assert '"actuator_authorized": true' not in flat
    assert '"physical_model_eligible": true' not in flat


def test_r2d_assertion_sensitivity_missing_rule5_fails():
    """Sensitivity control: the integrated assertion helper must fail when
    the rule_5 node is missing (proves the assertion detects absence)."""
    body = {
        "status": "monitoring_with_disease_result",
        "disease_monitoring": {"prediction": {"status": "inconclusive"}},
    }
    with pytest.raises(KeyError):
        _assert_integrated_rule5(body)


def test_r2d_assertion_sensitivity_wrong_authority_flag_fails():
    """Sensitivity control: any wrong authority flag fails the assertion
    (proves the assertion is not vacuously true)."""
    body = {
        "status": "monitoring_with_disease_result",
        "disease_monitoring": {
            "rule5_guidance": None,
            "rule_5": {
                "details": {
                    "automatic_treatment": True,   # deliberately wrong
                    "guidance_only_no_actuation": True,
                    "diagnosis_confirmed": False,
                    "agronomist_approved": False,
                    "input_compatibility": {
                        "physical_model_eligible": False,
                        "actuator_authorized": False,
                    },
                }
            },
        },
    }
    with pytest.raises(AssertionError):
        _assert_integrated_rule5(body)


def test_r2d_assertion_sensitivity_wrong_compat_flag_fails():
    body = {
        "status": "monitoring_with_disease_result",
        "disease_monitoring": {
            "rule5_guidance": None,
            "rule_5": {
                "details": dict(
                    AUTHORITY_FALSE,
                    input_compatibility={
                        "physical_model_eligible": False,
                        "actuator_authorized": True,   # deliberately wrong
                    },
                )
            },
        },
    }
    with pytest.raises(AssertionError):
        _assert_integrated_rule5(body)


def test_real_route_rule5_authority_and_provenance():
    r = client.post(
        "/api/v1/disease/predict",
        data={"crop_type": "tomato", "setting": "greenhouse", "stage": "vegetative"},
        files={"file": ("leaf.jpg", synthetic_leaf_jpeg(), "image/jpeg")},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    r5 = body["rule_5"]
    _assert_authority(r5)
    details = r5["details"]
    assert details["model_version"] == TOMATO_VERSION
    assert details["model_registry_key"] == "v1"
    if "guidance_reviewed" in details:
        assert details["guidance_reviewed"] is not True
    assert details["result_type"] in ("disease", "healthy", "inconclusive")
    # provenance of the model contract fields
    pred = body["prediction"]
    assert pred["model_version"] == TOMATO_VERSION
    assert pred["model_registry_key"] == "v1"
    assert pred["model_release_status"] == "validation_blocked_development_only"
    # No actuator claim is reachable from this endpoint payload.
    flat = json.dumps(body)
    assert '"actuator_authorized": false' in flat
    assert '"physical_model_eligible": false' in flat
    assert '"automatic_treatment": true' not in flat
