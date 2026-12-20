"""GC-G03-S02 / CP02.3 — an *approved* prediction, with its provenance, or an honest refusal.

Installing torch and ultralytics is not the requirement; the requirement is that a prediction
can only come from the pinned, digest-verified package, scoring the exact bytes the receipt
committed, recorded with the identity of the runtime that actually ran it, and still classified
development-only with no qualification claimed.

These controls therefore attack the correspondence itself: they tamper with the artifacts in a
copy of the tree, substitute different image bytes, pass a class map that does not match the
registry, and try to promote a synthetic control to an operational result. Each attack must be
refused, and the refusals must be visible in the state rather than only in an exception. If the
approved artifacts or the authorized runtime cannot be recovered at all, the section proves the
degraded path and claims no qualification -- it never asserts that this machine lacks a model.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil

import pytest

from services.g03.constants import EXECUTION_ACTUAL, EXECUTION_SYNTHETIC
from services.g03.errors import G03Refused, G03Unavailable
from services.g03.model import (ApprovedModelRuntime, SyntheticFixturePredictor, class_mapping,
                                load_approved_pin, model_runtime_identity, package_manifest,
                                publishable)
from tests.g03 import _support as S

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture()
def world(tmp_path):
    return S.provision(tmp_path)


def _copy_model_tree(tmp_path) -> str:
    """A private copy of the registry and the package, so tampering cannot touch the repo."""
    root = tmp_path / "model-root"
    shutil.copytree(os.path.join(REPO_ROOT, "models"), str(root / "models"))
    shutil.copy2(os.path.join(REPO_ROOT, "model_registry.json"), str(root / "model_registry.json"))
    return str(root)


def _package_path(root: str) -> str:
    load_approved_pin(root, crop="cucumber")                              # the pin must resolve
    return os.path.join(root, "models", "cucumber", "v1")


def _registry_entry(root: str) -> dict:
    with open(os.path.join(root, "model_registry.json"), "r", encoding="utf-8") as handle:
        registry = json.load(handle)
    active = registry["active"]["cucumber"]
    return registry["models"]["cucumber"][active]


# --------------------------------------------------------------------------- #
# 1. the registry, the manifest and the class map actually correspond
# --------------------------------------------------------------------------- #
def test_the_pinned_package_manifest_covers_every_artifact_it_claims():
    pin = load_approved_pin(REPO_ROOT, crop="cucumber")
    directory = _package_path(REPO_ROOT)
    manifest = package_manifest(directory)
    entry = _registry_entry(REPO_ROOT)
    assert manifest["files"], manifest
    # every file the manifest lists is present and its digest is the digest on disk
    for name, digest in manifest["files"].items():
        path = os.path.join(directory, name)
        assert os.path.isfile(path), name
        with open(path, "rb") as handle:
            assert hashlib.sha256(handle.read()).hexdigest() == digest, name
    # the registry's declared artifacts are the files the manifest covers, digest for digest
    assert manifest["files"][os.path.basename(entry["weights"])] == pin.weights_sha256
    assert manifest["files"][os.path.basename(entry["detector"])] == entry["detector_sha256"]
    assert pin.weights_sha256 == entry["weights_sha256"]
    assert entry["release_status"] == "development_only_external_validation_pending"
    assert manifest["package_version"] == pin.version


def test_the_class_map_is_the_registry_class_set_and_is_frozen_for_reserved_test():
    pin = load_approved_pin(REPO_ROOT, crop="cucumber")
    directory = _package_path(REPO_ROOT)
    mapping = class_mapping(directory, pin)
    assert mapping["classes"] == list(pin.classes)
    assert mapping["policy_status"] == "frozen_for_reserved_test"
    assert mapping["classes_sha256"] and mapping["policy_sha256"]
    # a class map that disagrees with the registry is refused, not silently reordered
    with pytest.raises(G03Refused):
        class_mapping(directory, type(pin)(**{**pin.__dict__,
                                              "classes": tuple(list(pin.classes) + ["Extra"])}))


# --------------------------------------------------------------------------- #
# 2. tampering with an artifact is refused before any scoring happens
# --------------------------------------------------------------------------- #
def test_a_tampered_weight_file_is_refused_rather_than_scored(tmp_path):
    root = _copy_model_tree(tmp_path)
    directory = _package_path(root)
    weights = os.path.join(directory, os.path.basename(_registry_entry(root)["weights"]))
    with open(weights, "r+b") as handle:
        handle.seek(64)
        original = handle.read(1)
        handle.seek(64)
        handle.write(bytes([original[0] ^ 0xFF]))
    with pytest.raises(G03Refused) as refused:
        ApprovedModelRuntime.open(root, crop="cucumber")
    detail = (refused.value.detail or "").lower()
    assert "digest" in detail or "manifest" in detail or "correspond" in detail, detail


def test_a_reordered_class_map_is_refused_rather_than_reindexed(tmp_path):
    """Reordering the labels would silently relabel every prediction. It must be refused."""
    root = _copy_model_tree(tmp_path)
    directory = _package_path(root)
    path = os.path.join(directory, "frozen_policy.json")
    with open(path, "r", encoding="utf-8") as handle:
        policy = json.load(handle)
    policy["classifier"]["classes"] = list(reversed(policy["classifier"]["classes"]))
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(policy, handle)
    pin = load_approved_pin(root, crop="cucumber")
    with pytest.raises(G03Refused) as refused:
        class_mapping(directory, pin)
    assert "disagree" in (refused.value.detail or "").lower()
    with pytest.raises(G03Refused):
        ApprovedModelRuntime.open(root, crop="cucumber")


# --------------------------------------------------------------------------- #
# 3. the prediction is attributed, and the bytes it scored are the stored bytes
# --------------------------------------------------------------------------- #
def test_an_operational_prediction_carries_the_exact_image_and_runtime_identity(world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path)
    raw = S.jpeg_bytes(noise=7)
    result = lifecycle.ingest(binding=world["binding"], raw_bytes=raw)
    outcomes = lifecycle.drain(worker_id="g03-model-worker")
    assert len(outcomes) == 1, outcomes
    assert outcomes[0]["state"] in ("SUCCEEDED", "INCONCLUSIVE",
                                    "UNAVAILABLE_OR_DEGRADED"), outcomes
    row = lifecycle.store.result(result["job_id"])
    assert row is not None
    payload = row["payload"]
    if row["execution_class"] != EXECUTION_ACTUAL:
        # the honest degraded path: reported, with the reason, and no label invented
        assert payload["execution_class"] != EXECUTION_ACTUAL
        assert payload["prediction"]["label"] is None
        assert payload.get("unavailable_reason")
        pytest.skip(f"approved runtime unavailable here: {payload.get('unavailable_reason')}")
    prediction = payload["prediction"]
    from services.g03.store import verify_stored

    stored = verify_stored(lifecycle.store.receipt(world["binding"]["capture_id"]),
                           byte_store=lifecycle.bytes)
    assert prediction["image_sha256"] == hashlib.sha256(stored).hexdigest()
    assert prediction["image_sha256"] == result["image"]["bytes_sha256"]
    assert prediction["label"] in load_approved_pin(REPO_ROOT, crop="cucumber").classes
    provenance = payload["prediction_provenance"]
    assert provenance["model_version"] == load_approved_pin(REPO_ROOT, crop="cucumber").version
    assert provenance["policy_sha256"] and provenance["class_map_sha256"]
    assert provenance["package_manifest_sha256"]
    assert provenance["runtime"]["python"] and provenance["runtime"]["device"]
    assert provenance["model_qualification_claimed"] is False
    assert provenance["release_status"] == "development_only_external_validation_pending"
    assert payload["diagnosis_confirmed"] is False
    # durable attribution to the exact claim that produced it
    attribution = payload["attribution"]
    assert attribution["capture_id"] == result["capture_id"]
    assert attribution["receipt_id"] == result["receipt_id"]
    assert attribution["inference_job_id"] == result["job_id"]
    assert attribution["fencing_token"] >= 1 and attribution["worker_id"] == "g03-model-worker"


def test_scoring_different_bytes_yields_a_different_image_digest(world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path)
    pin = load_approved_pin(REPO_ROOT, crop="cucumber")
    runtime = ApprovedModelRuntime.open(REPO_ROOT, crop="cucumber")
    first = runtime.predict(image_bytes=S.jpeg_bytes(noise=3), pin=pin)
    second = runtime.predict(image_bytes=S.jpeg_bytes(noise=5), pin=pin)
    assert first["image_sha256"] != second["image_sha256"]
    assert first["image_sha256"] == hashlib.sha256(S.jpeg_bytes(noise=3)).hexdigest()
    for outcome in (first, second):
        assert outcome["label"] in pin.classes
        assert outcome["model_version"] == pin.version
        assert 0.0 <= float(outcome["confidence"]) <= 100.0
        assert outcome["release_status"] == "development_only_external_validation_pending"
        assert outcome["model_qualification_claimed"] is False


# --------------------------------------------------------------------------- #
# 4. the runtime identity is reported, including where it deviates from the pin
# --------------------------------------------------------------------------- #
def test_the_runtime_identity_reports_its_own_deviations(world, tmp_path):
    pin = load_approved_pin(REPO_ROOT, crop="cucumber")
    directory = _package_path(REPO_ROOT)
    identity = model_runtime_identity(directory)
    assert identity["python"] and identity["implementation"] and identity["platform"]
    assert identity["packages"]["torch"] is not None
    assert identity["device"] in ("cpu", "cuda")
    assert identity["declared_environment"]["python"]
    assert identity["qualified_by_pin"] in (True, False)
    # a deviation is a deviation whether or not it is convenient: if the interpreter differs
    # from the package's declared environment, it must appear in the deviations list
    declared_python = identity["declared_environment"]["python"]
    observed_python = identity["python"]
    if declared_python != observed_python:
        assert any(d["field"] == "python" for d in identity["deviations"]), identity
        assert identity["qualified_by_pin"] is False
        assert pin.version


# --------------------------------------------------------------------------- #
# 5. synthetic controls cannot be promoted, and unavailability cannot be dressed up
# --------------------------------------------------------------------------- #
def test_a_synthetic_control_result_can_never_pass_as_an_operational_result(world, tmp_path):
    synthetic = SyntheticFixturePredictor(label="Gummy_Stem_Blight")
    lifecycle = S.lifecycle(world, tmp_path, predictor=synthetic, require_actual=False)
    result = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    outcomes = lifecycle.drain(worker_id="g03-synthetic-worker")
    assert outcomes and outcomes[0]["state"] in ("SUCCEEDED", "INCONCLUSIVE",
                                                "UNAVAILABLE_OR_DEGRADED")
    row = lifecycle.store.result(result["job_id"])
    assert row["execution_class"] == EXECUTION_SYNTHETIC
    assert row["payload"]["prediction"]["label"] in (None, "Gummy_Stem_Blight")
    # the synthetic result is NOT publishable to an operational consumer, and says so
    with pytest.raises(G03Refused):
        publishable(EXECUTION_SYNTHETIC, require_actual=True)
    publishable(EXECUTION_SYNTHETIC, require_actual=False)      # visible, but not operational
    # an operational consumer reading the store sees the class, not just a label
    status = lifecycle.status(world["binding"]["capture_id"])
    assert status.get("execution_class") in (None, EXECUTION_SYNTHETIC)


def test_an_absent_runtime_produces_unavailability_and_claims_no_qualification(world, tmp_path):
    """Force the unavailable branch and check what it actually writes."""
    lifecycle = S.lifecycle(world, tmp_path)
    lifecycle._approved_runtime = None
    lifecycle.predictor = None
    lifecycle.require_actual_prediction = True

    def no_runtime(root, *, crop=None):
        raise G03Unavailable("approved runtime deliberately withheld by the control")

    import services.g03.lifecycle as lifecycle_module

    original = lifecycle_module.ApprovedModelRuntime.open
    lifecycle_module.ApprovedModelRuntime.open = staticmethod(no_runtime)
    try:
        result = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
        outcomes = lifecycle.drain(worker_id="g03-unavailable-worker")
    finally:
        lifecycle_module.ApprovedModelRuntime.open = original
    assert outcomes and outcomes[0]["state"] == "UNAVAILABLE_OR_DEGRADED", outcomes
    row = lifecycle.store.result(result["job_id"])
    # unavailability is a retryable settlement, so it publishes no result row -- and the
    # honest reason is durable on the job instead of being computed and dropped
    assert row is None or row["execution_class"] != EXECUTION_ACTUAL
    assert lifecycle.store.job(result["job_id"])["state"] == "UNAVAILABLE_OR_DEGRADED"
    status = lifecycle.status(world["binding"]["capture_id"])
    assert status["state"] == "unavailable" and status["label"] is None
    assert status["confidence"] is None
    assert status["reason"] and status["reason"] != "MODEL_OR_DEPENDENCY_UNAVAILABLE", status
    assert "MODEL_RUNTIME_UNAVAILABLE" in status["reason"] or "unavailable" in \
        status["reason"].lower(), status
