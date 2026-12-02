"""A2 CP02 — C3 cucumber hybrid model execution + fusion branches (A2-04; new).

Evidence classes:
  REAL_*      — actual classifier and/or detector weights executed on inputs.
  CONTROLLED_* — narrow deterministic seams at the model-execution boundary
                 (detector boxes and/or classifier logits replaced); the real
                 consumer logic under test is the fusion decision code in
                 models/cucumber/v1/inference.py (_roi, use_roi, chosen,
                 confidence scaling) plus adapters.predict normalization.

No accuracy claim is made anywhere; inputs are synthetic and disclosed.
Import order matters (documented M3-B hazard): torch before tensorflow.
"""
from __future__ import annotations

import torch  # noqa: F401  (must precede any tensorflow import)

import importlib.util
import json
from importlib import metadata as importlib_metadata
import math

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import agrisense.adapters as adapters
import agrisense.registry as registry
from agrisense.adapters import ModelUnavailable, get_adapter, predict
from agrisense.api import app as disease_app
from agrisense.images import read_upload

from tests_disease.parallel_s4.helpers import (
    canned_raw,
    patch_adapters_predict,
    sha256_file,
    synthetic_leaf_jpeg,
)

client = TestClient(disease_app)

EXPECTED_CUCUMBER_MODEL_VERSION = "cucumber-model-v1.0.0"
EXPECTED_CUCUMBER_CLASSES = [
    "Anthracnose",
    "Bacterial_Wilt",
    "Downy_Mildew",
    "Healthy",
    "Powdery_Mildew",
    "Gummy_Stem_Blight",
]
EXPECTED_WEIGHTS_SHA = "22b80a1570ee071341eee00cb64b25834667388b0d97c08856721c93cb0bb0a0"
EXPECTED_DETECTOR_SHA = "15d4399e4f20ff774969cab2c06495e13c96fb2365b707d3a278e54fcaf57ec2"
EXPECTED_DETECTOR_LABELS = {"angular_lesions", "anthracnose", "healthy", "leaf_miner"}

# Frozen science identities (docs/M3/evidence/cp06-1/scientific-artifacts.sha256)
MANIFEST_IDENTITIES = {
    "models/cucumber/v1/inference.py": "a78522ba401761ffb8590fd15d5c61f6fb556b543b2c74840ae2d0edc81f4b73",
    "models/cucumber/v1/frozen_policy.json": "1e2df3ace0b9f5214b8ce3e8406e56ea8af9099552feb37b20ee3c2144e0a530",
    "models/cucumber/v1/portable_preprocessing.py": "f51de68704318c4c053d748824c9d30a4f7373bf73a81e968963ce58087df014",
}


def _cucumber_entry():
    return registry.read_registry()["models"]["cucumber"]["v1"]


def _real_adapter():
    entry = _cucumber_entry()
    return get_adapter("cucumber", "v1", entry["weights_sha256"])


def _policy():
    return json.loads(
        (registry.ROOT / "models/cucumber/v1/frozen_policy.json").read_text(encoding="utf-8")
    )


# --------------------------------------------------------------------------
# Registry / frozen-policy identity (A2-04.a / A2-04.e)
# --------------------------------------------------------------------------

def test_registry_cucumber_contract_and_preload_sha():
    data = registry.read_registry()
    assert data["active"]["cucumber"] == "v1"
    entry = data["models"]["cucumber"]["v1"]
    assert entry["version"] == EXPECTED_CUCUMBER_MODEL_VERSION
    assert entry["adapter_type"] == "cucumber_hybrid_v1"
    assert entry["confidence_unit"] == "percent"
    assert entry["classes"] == EXPECTED_CUCUMBER_CLASSES
    assert entry["weights_sha256"] == EXPECTED_WEIGHTS_SHA
    assert entry["detector_sha256"] == EXPECTED_DETECTOR_SHA
    assert entry["release_status"] == "development_only_external_validation_pending"
    # Pre-load digest guarantee for BOTH model artifacts.
    assert sha256_file(registry.ROOT / entry["weights"]) == EXPECTED_WEIGHTS_SHA
    assert sha256_file(registry.ROOT / entry["detector"]) == EXPECTED_DETECTOR_SHA
    registry.ensure_artifact(entry["weights"], EXPECTED_WEIGHTS_SHA)
    registry.ensure_artifact(entry["detector"], EXPECTED_DETECTOR_SHA)


def test_frozen_policy_is_frozen_and_matches_artifacts():
    policy = _policy()
    assert policy["status"] == "frozen_for_reserved_test"
    assert policy["model_version"] == EXPECTED_CUCUMBER_MODEL_VERSION
    entry = _cucumber_entry()
    # Branch policy: default full-image; override only on the frozen condition.
    assert policy["fusion"]["default"] == "full_image_classifier"
    assert policy["fusion"]["override_condition"] == (
        "selected_valid_yolo_roi_label == anthracnose "
        "AND roi_classifier_prediction == Anthracnose"
    )
    assert policy["fusion"]["override_class"] == "Anthracnose"
    assert policy["fusion"]["use_ground_truth_boxes"] is False
    # Frozen thresholds consumed by the code path.
    det = policy["detector"]
    assert det["confidence_threshold"] == 0.25
    assert det["iou_threshold"] == 0.7
    assert det["imgsz"] == 640
    assert det["roi_margin"] == 0.25
    assert det["min_roi_side_pixels"] == 4
    assert policy["classifier"]["calibration_temperature"] == 0.53787
    assert policy["classifier"]["classes"] == EXPECTED_CUCUMBER_CLASSES
    # Policy digests == registry digests == on-disk artifacts.
    policy_dir = registry.ROOT / "models/cucumber/v1"
    assert sha256_file(policy_dir / "bestmodel.pt") == policy["classifier"]["sha256"] == EXPECTED_WEIGHTS_SHA
    assert sha256_file(policy_dir / "lesion_detector_yolo11n.pt") == policy["detector"]["sha256"] == EXPECTED_DETECTOR_SHA
    assert policy["classifier"]["sha256"] == entry["weights_sha256"]
    assert policy["detector"]["sha256"] == entry["detector_sha256"]
    for rel, want in MANIFEST_IDENTITIES.items():
        assert sha256_file(registry.ROOT / rel) == want
    # Output contract + OOD gates (disclosed: gate validation failed upstream;
    # no OOD probability or unknown-disease claim is permitted).
    assert policy["output_contract"] == [
        "predicted_class", "confidence", "status", "model_version",
    ]
    assert policy["ood_policy"]["knn_gate"] is False
    assert policy["ood_policy"]["automatic_leaf_miner_abstention"] is False
    assert policy["ood_policy"]["clinical_or_agronomic_diagnosis_certified"] is False
    assert policy["ood_policy"]["not_supported_for_unusable_input"] is True
    assert policy["evidence"]["ood_gate_validation_failed"] is True
    assert policy["reserved_classifier_test_used"] is False
    assert policy["roboflow_test_used"] is False


def test_adapter_pipeline_carries_frozen_constants():
    predictor = _real_adapter().pipeline
    assert predictor.conf == 0.25
    assert predictor.iou == 0.7
    assert predictor.imgsz == 640
    assert predictor.min_side == 4
    assert predictor.margin == 0.25
    assert predictor.temperature == 0.53787
    assert set(predictor.detector_names.values()) == EXPECTED_DETECTOR_LABELS
    assert predictor.classes == EXPECTED_CUCUMBER_CLASSES
    assert predictor.policy["model_version"] == EXPECTED_CUCUMBER_MODEL_VERSION
    assert predictor.detector is not None
    assert predictor.classifier is not None


# --------------------------------------------------------------------------
# REAL execution (A2-04.b / A2-04.c)
# --------------------------------------------------------------------------

def test_real_direct_prediction_percent_to_probability():
    image, info = read_upload(synthetic_leaf_jpeg())
    assert info["format"] == "JPEG"
    # Pipeline contract: percent scale, frozen policy version.
    pipe_out = _real_adapter().pipeline.predict(image)
    assert pipe_out["status"] == "accepted"
    assert 0.0 <= pipe_out["confidence"] <= 100.0
    assert pipe_out["model_version"] == EXPECTED_CUCUMBER_MODEL_VERSION
    # Adapter contract: percent -> normalized probability for the API.
    result = predict("cucumber", image)
    assert result["status"] == "classified"
    assert result["predicted_class"] in EXPECTED_CUCUMBER_CLASSES
    conf = result["confidence"]
    assert isinstance(conf, float) and math.isfinite(conf)
    assert 0.0 <= conf <= 1.0
    assert conf == round(pipe_out["confidence"] / 100.0, 6)
    assert result["raw_status"] == "accepted"
    assert result["raw_predicted_class"] == result["predicted_class"]
    assert result["model_version"] == EXPECTED_CUCUMBER_MODEL_VERSION
    assert result["model_registry_key"] == "v1"
    assert result["model_release_status"] == "development_only_external_validation_pending"


def test_real_route_prediction_envelope():
    r = client.post(
        "/api/v1/disease/predict",
        data={"crop_type": "cucumber"},
        files={"file": ("leaf.jpg", synthetic_leaf_jpeg(), "image/jpeg")},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    pred = body["prediction"]
    assert pred["predicted_class"] in EXPECTED_CUCUMBER_CLASSES
    assert pred["model_version"] == EXPECTED_CUCUMBER_MODEL_VERSION
    assert 0.0 <= pred["confidence"] <= 1.0
    assert body["image_validation"]["format"] == "JPEG"
    details = body["rule_5"]["details"]
    assert details["automatic_treatment"] is False
    assert details["guidance_only_no_actuation"] is True
    assert details["input_compatibility"]["physical_model_eligible"] is False
    assert details["input_compatibility"]["actuator_authorized"] is False
    assert details["diagnosis_confirmed"] is False
    assert details["agronomist_approved"] is False


def test_real_hybrid_execution_with_debug_fusion_fields():
    """REAL_CLASSIFIER_EXECUTION + REAL_DETECTOR_EXECUTION + fusion decision.

    Both the ROI detector and the ROI classifier run inside
    predict_batch_with_debug; the observed fusion branch is recorded honestly
    (on a solid synthetic image the detector typically finds no eligible
    lesion, so the default full-image branch is expected — that is an
    observation, not a fixture-driven outcome)."""
    image, _ = read_upload(synthetic_leaf_jpeg())
    outputs, debug = _real_adapter().pipeline.predict_batch_with_debug([image])
    assert len(outputs) == 1 and len(debug) == 1
    out, dbg = outputs[0], debug[0]
    assert set(out) == {"predicted_class", "confidence", "status", "model_version"}
    assert out["status"] == "accepted"
    assert out["predicted_class"] in EXPECTED_CUCUMBER_CLASSES
    assert 0.0 <= out["confidence"] <= 100.0
    assert out["model_version"] == EXPECTED_CUCUMBER_MODEL_VERSION
    # Detector actually executed: roi_label is produced by real detector
    # inference (empty detections yield 'none').
    assert dbg["roi_label"] in EXPECTED_DETECTOR_LABELS | {"none"}
    # Fusion decision consistency with the frozen selection rule.
    assert out["predicted_class"] == dbg["fusion_prediction"]
    if dbg["roi_label"] == "anthracnose" and dbg["roi_prediction"] == "Anthracnose":
        assert dbg["fusion_prediction"] == "Anthracnose"
    else:
        assert dbg["fusion_prediction"] == dbg["full_prediction"]


def test_unsupported_input_is_inconclusive_real_fault_path():
    """read_image failure (undecodable input) -> inconclusive, never a class."""
    predictor = _real_adapter().pipeline
    out = predictor.predict(b"garbage-not-an-image")
    assert out["status"] == "inconclusive"
    assert out["predicted_class"] == "Not Supported"
    assert out["confidence"] == 0.0
    assert out["model_version"] == EXPECTED_CUCUMBER_MODEL_VERSION


# --------------------------------------------------------------------------
# CONTROLLED branch verification (seams at model-execution boundary only)
# --------------------------------------------------------------------------

class _Boxes:
    def __init__(self, xyxy, conf, cls):
        self.xyxy = torch.as_tensor(xyxy, dtype=torch.float32)
        self.conf = torch.as_tensor(conf, dtype=torch.float32)
        self.cls = torch.as_tensor(cls, dtype=torch.float32)

    def __len__(self):
        return len(self.xyxy)


class _Det:
    def __init__(self, xyxy=(), conf=(), cls=(), shape=(1000, 1000)):
        self.boxes = _Boxes(list(xyxy), list(conf), list(cls))
        self.orig_shape = shape


def _roi(predictor, det):
    """Call the real _roi selection/filtering code with a synthetic detection."""
    crop = Image.new("RGB", (1000, 1000), (70, 135, 70))
    return predictor._roi(crop, det)


def test_controlled_roi_candidate_filters_real_code():
    predictor = _real_adapter().pipeline
    names = EXPECTED_DETECTOR_LABELS
    idx = {n: i for i, n in enumerate(["angular_lesions", "anthracnose", "healthy", "leaf_miner"])}
    # no detections -> none (default branch precondition)
    _, label = _roi(predictor, _Det())
    assert label == "none"
    # healthy candidate skipped
    _, label = _roi(predictor, _Det([(100, 100, 400, 400)], [0.9], [idx["healthy"]]))
    assert label == "none"
    # non-finite box skipped
    _, label = _roi(
        predictor,
        _Det([(float("nan"), 100, 400, 400)], [0.9], [idx["anthracnose"]]),
    )
    assert label == "none"
    # degenerate box skipped
    _, label = _roi(predictor, _Det([(300, 100, 100, 400)], [0.9], [idx["anthracnose"]]))
    assert label == "none"
    # too small after margin skip (1px box -> expanded still < 4px)
    _, label = _roi(predictor, _Det([(500, 500, 501, 501)], [0.9], [idx["anthracnose"]]))
    assert label == "none"
    # non-finite confidence skipped
    _, label = _roi(
        predictor,
        _Det([(100, 100, 400, 400)], [float("nan")], [idx["anthracnose"]]),
    )
    assert label == "none"
    # eligible anthracnose lesion selected
    roi, label = _roi(predictor, _Det([(100, 100, 400, 400)], [0.9], [idx["anthracnose"]]))
    assert label == "anthracnose"
    assert roi.size[0] < 1000 and roi.size[1] < 1000


class _FakeClassifierModule:
    """Replaces ONLY classifier logits (module call contract: batch -> (N,C)
    tensor); fusion decision code stays real. First call serves the full-image
    batch, second call serves the ROI batch."""

    def __init__(self, full_row, roi_row):
        self.full = torch.as_tensor(full_row, dtype=torch.float32)
        self.roi = torch.as_tensor(roi_row, dtype=torch.float32)
        self.calls = 0

    def __call__(self, batch):
        row = self.full if self.calls == 0 else self.roi
        self.calls += 1
        return row.unsqueeze(0).repeat(len(batch), 1)


def _fusion_run(monkeypatch, det, full_row, roi_row):
    predictor = _real_adapter().pipeline
    monkeypatch.setattr(predictor, "classifier", _FakeClassifierModule(full_row, roi_row))
    monkeypatch.setattr(
        predictor.detector, "predict", lambda source=None, **kw: [det]
    )
    crop = Image.new("RGB", (1000, 1000), (70, 135, 70))
    outputs, debug = predictor.predict_batch_with_debug([crop])
    return outputs[0], debug[0]


def _row(label_index, peak=8.0):
    row = [0.0] * len(EXPECTED_CUCUMBER_CLASSES)
    row[label_index] = peak
    return row


def test_controlled_roi_override_branch(monkeypatch):
    """CONTROLLED_ROI_OVERRIDE: detector says anthracnose AND ROI classifier
    says Anthracnose -> chosen = roi branch (real selection code)."""
    idx = {n: i for i, n in enumerate(
        ["angular_lesions", "anthracnose", "healthy", "leaf_miner"]
    )}
    det = _Det([(100, 100, 400, 400)], [0.9], [idx["anthracnose"]])
    anthracnose = EXPECTED_CUCUMBER_CLASSES.index("Anthracnose")
    downy = EXPECTED_CUCUMBER_CLASSES.index("Downy_Mildew")
    out, dbg = _fusion_run(
        monkeypatch, det, _row(downy), _row(anthracnose)
    )
    assert dbg["roi_label"] == "anthracnose"
    assert dbg["roi_prediction"] == "Anthracnose"
    assert out["predicted_class"] == "Anthracnose"
    assert dbg["fusion_prediction"] == "Anthracnose"
    # confidence = softmax(roi_logits / T)[Anthracnose] * 100, round 2
    T = 0.53787
    logits = torch.tensor(_row(anthracnose), dtype=torch.float32)
    expected = round(float(torch.softmax(logits / T, dim=-1)[anthracnose]) * 100, 2)
    assert out["confidence"] == expected


def test_controlled_classifier_disagreement_uses_full_image(monkeypatch):
    """roi_label == anthracnose but ROI classifier disagrees -> full branch."""
    idx = {n: i for i, n in enumerate(
        ["angular_lesions", "anthracnose", "healthy", "leaf_miner"]
    )}
    det = _Det([(100, 100, 400, 400)], [0.9], [idx["anthracnose"]])
    downy = EXPECTED_CUCUMBER_CLASSES.index("Downy_Mildew")
    out, dbg = _fusion_run(monkeypatch, det, _row(downy), _row(downy))
    assert dbg["roi_label"] == "anthracnose"
    assert out["predicted_class"] == dbg["full_prediction"]
    assert out["predicted_class"] == "Downy_Mildew"


def test_controlled_detector_label_blocks_override(monkeypatch):
    """Detector says a non-anthracnose lesion -> override impossible (full)."""
    idx = {n: i for i, n in enumerate(
        ["angular_lesions", "anthracnose", "healthy", "leaf_miner"]
    )}
    det = _Det([(100, 100, 400, 400)], [0.9], [idx["angular_lesions"]])
    anthracnose = EXPECTED_CUCUMBER_CLASSES.index("Anthracnose")
    downy = EXPECTED_CUCUMBER_CLASSES.index("Downy_Mildew")
    out, dbg = _fusion_run(monkeypatch, det, _row(downy), _row(anthracnose))
    assert dbg["roi_label"] == "angular_lesions"
    assert out["predicted_class"] == dbg["full_prediction"]
    assert out["predicted_class"] == "Downy_Mildew"


def test_controlled_no_eligible_roi_uses_full_image(monkeypatch):
    det = _Det()  # empty detections
    anthracnose = EXPECTED_CUCUMBER_CLASSES.index("Anthracnose")
    downy = EXPECTED_CUCUMBER_CLASSES.index("Downy_Mildew")
    out, dbg = _fusion_run(monkeypatch, det, _row(downy), _row(anthracnose))
    assert dbg["roi_label"] == "none"
    assert out["predicted_class"] == dbg["full_prediction"]
    assert out["predicted_class"] == "Downy_Mildew"


# --------------------------------------------------------------------------
# Missing dependency / registry failure states
# --------------------------------------------------------------------------

def test_missing_ultralytics_is_model_unavailable(monkeypatch):
    """Optional-dependency absence is typed unavailable, never a silent
    classifier fallback (seam: sys.modules entry None simulates absence)."""
    import sys

    adapters.get_adapter.cache_clear()
    monkeypatch.setitem(sys.modules, "ultralytics", None)
    with pytest.raises(ModelUnavailable, match="ultralytics"):
        get_adapter("cucumber", "v1", EXPECTED_WEIGHTS_SHA)
    adapters.get_adapter.cache_clear()


def test_cucumber_detector_digest_mismatch_is_503(monkeypatch, tmp_path):
    from tests_disease.parallel_s4.helpers import sandbox_model_registry

    sandbox_model_registry(
        tmp_path,
        monkeypatch,
        extra_files=[
            "models/cucumber/v1/bestmodel.pt",
            "models/cucumber/v1/lesion_detector_yolo11n.pt",
            "models/cucumber/v1/inference.py",
            "models/cucumber/v1/portable_preprocessing.py",
            "models/cucumber/v1/frozen_policy.json",
        ],
    )
    data = registry.read_registry()
    data["models"]["cucumber"]["v1"]["detector_sha256"] = "1" * 64
    registry.REGISTRY_PATH.write_text(json.dumps(data), encoding="utf-8")
    r = client.post(
        "/api/v1/disease/predict",
        data={"crop_type": "cucumber"},
        files={"file": ("leaf.jpg", synthetic_leaf_jpeg(), "image/jpeg")},
    )
    assert r.status_code == 503
    assert "Artifact SHA-256 mismatch" in r.json()["detail"]
    assert "lesion_detector_yolo11n.pt" in r.json()["detail"]


def test_cucumber_fault_wrong_version_is_503(monkeypatch):
    patch_adapters_predict(
        monkeypatch,
        {
            "status": "classified",
            "model_version": "cucumber-model-v9.9.9",
            "predicted_class": "Healthy",
            "confidence": 91.0,
        },
    )
    r = client.post(
        "/api/v1/disease/predict",
        data={"crop_type": "cucumber"},
        files={"file": ("leaf.jpg", synthetic_leaf_jpeg(), "image/jpeg")},
    )
    assert r.status_code == 503
    assert r.json()["detail"] == "Model reported a different version than the registry"


def test_existing_ultralytics_skip_contract_explained():
    """The legacy skip at tests_disease/test_integration_contracts.py:181 is
    reached only when ultralytics is absent; this environment has it, so that
    test skips and the real hybrid is exercised in THIS file instead."""
    if importlib.util.find_spec("ultralytics") is None:
        pytest.skip("ultralytics absent in this environment; legacy skip applies")
    assert importlib_metadata.version("ultralytics")  # installed; version recorded by runner
