"""P6 CP03 Directive 05 — R13: trusted execution provenance boundary.

THE DEFECT UNDER TEST
---------------------
Entry-code provenance recorded `getattr(self.predictor, "execution_class",
SYNTHETIC_FIXTURE_CONTROL)`. Any injected object declaring
`execution_class = "ACTUAL_APPROVED_MODEL_EXECUTION"` was persisted as a real
model execution — provenance cannot be established by an attribute on an
untrusted object.

THE CORRECTION
--------------
Execution provenance comes from the TRUSTED configuration of the worker:

* approved mode (default; requires the exact `ApprovedModelPredictor` type) ->
  `ACTUAL_APPROVED_MODEL_EXECUTION`, provenance bound to the approved wrapper
  loader digests, CPU-policy required, approved runtime required;
* synthetic mode -> explicit TEST BOUNDARY only
  (`execution_mode="synthetic"` + `permit_synthetic_fixture=True`) ->
  `SYNTHETIC_FIXTURE_CONTROL`; the injected object's DECLARED class is
  recorded verbatim and a mismatch is flagged `declared_matches_trusted=False`
  — never promoted to real;
* any other object in approved mode is refused at construction (ValueError);
  injecting a predictor without the explicit test boundary is refused.

Discriminators: spoofed fixture, missing runtime, CPU policy violation, wrong
artifact identity, wrong crop/model version, success, policy abstention.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import p6_cp03_support as SUP03  # noqa: E402

W = SUP03.W
SUP = SUP03.SUP


class _SpoofPredictor:
    """A fixture object claiming to be a real approved execution (the R13 defect)."""

    name = "SpoofPredictor"
    execution_class = "ACTUAL_APPROVED_MODEL_EXECUTION"
    requires_approved_runtime = True

    def __init__(self, prediction=None):
        self.calls = []
        self._prediction = prediction

    def predict(self, *, crop, raw_bytes):
        self.calls.append({"crop": crop, "byte_length": len(raw_bytes)})
        return W.PredictorOutput(
            prediction=dict(self._prediction or SUP03.cucumber_prediction()),
            decode={"format": "JPEG"},
        )


def _store(tmp_path):
    clock = SUP03._ListClock()
    service, bs, rs, js, root = SUP03.make_store(tmp_path, clock=clock)
    admission, payload, result = SUP03.ingest_valid(service)
    assert result.accepted is True, (result.reason_code, result.detail)
    ga = SUP03.default_inference_authority(result.receipt)
    return clock, service, bs, rs, js, admission, payload, result, ga


def _worker(js, bs, rs, clock, service, ga, *, predictor=None, **kwargs):
    defaults = dict(
        byte_store=bs, receipt_store=rs, job_store=js, clock=clock,
        authority=SUP03.default_authority(), inference_authority=ga,
        predictor=predictor if predictor is not None else SUP03.FixturePredictor(),
        service=service, enforce_cpu_policy=False,
        execution_mode=W.EXECUTION_MODE_SYNTHETIC, permit_synthetic_fixture=True,
    )
    defaults.update(kwargs)
    return W.P6InferenceWorker(**defaults)


# --------------------------------------------------------------------------- #
# Constant surface
# --------------------------------------------------------------------------- #
def test_r13_execution_mode_constants():
    assert W.EXECUTION_MODE_APPROVED == "approved"
    assert W.EXECUTION_MODE_SYNTHETIC == "synthetic"
    assert W.EXECUTION_PATH_APPROVED == "APPROVED_MODEL_EXECUTION"
    assert W.EXECUTION_PATH_SYNTHETIC == "SYNTHETIC_FIXTURE_INJECTION"
    assert W.EXECUTION_CLASS_REAL == "ACTUAL_APPROVED_MODEL_EXECUTION"
    assert W.EXECUTION_CLASS_FIXTURE == "SYNTHETIC_FIXTURE_CONTROL"


# --------------------------------------------------------------------------- #
# Discriminator 1: spoofed fixture in approved mode is refused
# --------------------------------------------------------------------------- #
def test_r13_spoofed_fixture_cannot_be_constructed_in_approved_mode(tmp_path):
    clock, service, bs, rs, js, admission, payload, result, ga = _store(tmp_path)
    with pytest.raises(ValueError) as exc:
        W.P6InferenceWorker(
            byte_store=bs, receipt_store=rs, job_store=js, clock=clock,
            authority=SUP03.default_authority(), inference_authority=ga,
            predictor=_SpoofPredictor(), service=service, enforce_cpu_policy=False,
        )
    message = str(exc.value).lower()
    assert "explicit test boundary" in message or "approved" in message


def test_r13_predictor_injection_requires_explicit_test_boundary(tmp_path):
    clock, service, bs, rs, js, admission, payload, result, ga = _store(tmp_path)
    with pytest.raises(ValueError):
        W.P6InferenceWorker(
            byte_store=bs, receipt_store=rs, job_store=js, clock=clock,
            authority=SUP03.default_authority(), inference_authority=ga,
            predictor=SUP03.FixturePredictor(), service=service,
            enforce_cpu_policy=False, execution_mode=W.EXECUTION_MODE_SYNTHETIC,
            permit_synthetic_fixture=False,
        )
    with pytest.raises(ValueError):
        W.P6InferenceWorker(
            byte_store=bs, receipt_store=rs, job_store=js, clock=clock,
            authority=SUP03.default_authority(), inference_authority=ga,
            predictor=SUP03.FixturePredictor(), service=service,
            enforce_cpu_policy=False, execution_mode=W.EXECUTION_MODE_APPROVED,
            permit_synthetic_fixture=True,
        )


def test_r13_synthetic_mode_cannot_host_approved_predictor(tmp_path):
    clock, service, bs, rs, js, admission, payload, result, ga = _store(tmp_path)
    with pytest.raises(ValueError):
        W.P6InferenceWorker(
            byte_store=bs, receipt_store=rs, job_store=js, clock=clock,
            authority=SUP03.default_authority(), inference_authority=ga,
            predictor=W.ApprovedModelPredictor(), service=service,
            enforce_cpu_policy=False, execution_mode=W.EXECUTION_MODE_SYNTHETIC,
            permit_synthetic_fixture=True,
        )


def test_r13_approved_mode_rejects_subclass_of_approved_predictor(tmp_path):
    """A SUBCLASS of the approved predictor is not the exact approved type."""

    class SubclassedApproved(W.ApprovedModelPredictor):
        name = "SubclassedApproved"

    clock, service, bs, rs, js, admission, payload, result, ga = _store(tmp_path)
    with pytest.raises(ValueError):
        W.P6InferenceWorker(
            byte_store=bs, receipt_store=rs, job_store=js, clock=clock,
            authority=SUP03.default_authority(), inference_authority=ga,
            predictor=SubclassedApproved(), service=service,
            enforce_cpu_policy=False,
        )


# --------------------------------------------------------------------------- #
# Discriminator 2: spoofed fixture in the explicit synthetic boundary is
# NEVER persisted as real
# --------------------------------------------------------------------------- #
def test_r13_spoofed_fixture_labels_synthetic_and_flags_mismatch(tmp_path):
    clock, service, bs, rs, js, admission, payload, result, ga = _store(tmp_path)
    spoof = _SpoofPredictor()
    worker = _worker(js, bs, rs, clock, service, ga, predictor=spoof)
    run = worker.process(result.handoff, admission=admission)
    assert run.outcome == W.STATE_SUCCEEDED and run.published is True
    # Trusted path says SYNTHETIC, not REAL — despite the declared attribute.
    assert run.execution_class == "SYNTHETIC_FIXTURE_CONTROL"
    assert run.execution_class != "ACTUAL_APPROVED_MODEL_EXECUTION"
    read_grant_id = SUP03.explicit_grant_id(
        ga, run.job_id, operation=SUP03.ADM.GRANT_OPERATION_READ_RESULT,
    )
    rb = worker.read_terminal_result(run.job_id, grant_id=read_grant_id)
    persisted = rb.payload
    assert persisted["execution_class"] == "SYNTHETIC_FIXTURE_CONTROL"
    execution = persisted["execution"]
    assert execution["trusted_execution_path"] == W.EXECUTION_PATH_SYNTHETIC
    assert execution["synthetic_fixture_opt_in"] is True
    assert execution["declared_execution_class"] == "ACTUAL_APPROVED_MODEL_EXECUTION"
    assert execution["declared_matches_trusted"] is False
    assert execution["approved_runtime_required"] is False
    assert execution["loader_digests"] is None
    assert execution["execution_mode"] == "synthetic"
    # The spoofed object actually ran (discriminator: the label lies, the path
    # tells the truth).
    assert len(spoof.calls) == 1


def test_r13_honest_fixture_declares_consistent_provenance(tmp_path):
    clock, service, bs, rs, js, admission, payload, result, ga = _store(tmp_path)
    worker = _worker(js, bs, rs, clock, service, ga)
    run = worker.process(result.handoff, admission=admission)
    execution = run.result["execution"]
    assert execution["declared_execution_class"] == "SYNTHETIC_FIXTURE_CONTROL"
    assert execution["declared_matches_trusted"] is True
    assert run.result["predictor"] == "FixturePredictor"
    assert run.result["execution_class"] == "SYNTHETIC_FIXTURE_CONTROL"


def test_r13_predictor_object_without_declaration_is_still_synthetic(tmp_path):
    clock, service, bs, rs, js, admission, payload, result, ga = _store(tmp_path)

    class BarePredictor:
        def predict(self, *, crop, raw_bytes):
            return W.PredictorOutput(prediction=SUP03.cucumber_prediction())

    worker = _worker(js, bs, rs, clock, service, ga, predictor=BarePredictor())
    run = worker.process(result.handoff, admission=admission)
    assert run.outcome == W.STATE_SUCCEEDED
    assert run.execution_class == "SYNTHETIC_FIXTURE_CONTROL"
    assert run.result["execution"]["declared_execution_class"] is None
    assert run.result["execution"]["declared_matches_trusted"] is False
    assert run.result["predictor"] == "BarePredictor"


# --------------------------------------------------------------------------- #
# Discriminator 3-4: missing runtime / CPU policy violation (approved path)
# --------------------------------------------------------------------------- #
def _approved_runtime_available() -> bool:
    return all(
        importlib.util.find_spec(name) is not None
        for name in ("torch", "torchvision", "ultralytics", "numpy")
    )


def test_r13_approved_mode_refuses_without_cpu_policy(tmp_path, monkeypatch):
    for key in W.CPU_POLICY_ENV:
        monkeypatch.delenv(key, raising=False)
    clock, service, bs, rs, js, admission, payload, result, ga = _store(tmp_path)
    worker = W.P6InferenceWorker(
        byte_store=bs, receipt_store=rs, job_store=js, clock=clock,
        authority=SUP03.default_authority(), inference_authority=ga,
        predictor=W.ApprovedModelPredictor(), service=service,
        enforce_cpu_policy=True,
    )
    assert worker.execution_mode == W.EXECUTION_MODE_APPROVED
    run = worker.process(result.handoff, admission=admission)
    assert run.outcome == "REFUSED"
    assert run.reason_code == "RUNTIME_POLICY_VIOLATION"
    assert run.published is False
    assert js.result_count() == 0


def _masked_cpu_env(monkeypatch):
    for key, value in W.CPU_POLICY_ENV.items():
        monkeypatch.setenv(key, value)


def test_r13_approved_mode_missing_runtime_is_unavailable_not_success(tmp_path, monkeypatch):
    """Without the approved runtime deps, the approved path never fabricates."""
    _masked_cpu_env(monkeypatch)
    clock, service, bs, rs, js, admission, payload, result, ga = _store(tmp_path)

    # Force the approved wrapper to raise ModuleNotFoundError deterministically.
    real_predict = W.APPROVED_ADAPTERS.predict

    def missing_runtime_predict(crop, image, version=None):
        raise ModuleNotFoundError("No module named 'ultralytics'")

    monkeypatch.setattr(W.APPROVED_ADAPTERS, "predict", missing_runtime_predict)
    worker = W.P6InferenceWorker(
        byte_store=bs, receipt_store=rs, job_store=js, clock=clock,
        authority=SUP03.default_authority(), inference_authority=ga,
        predictor=W.ApprovedModelPredictor(), service=service,
        enforce_cpu_policy=False,
    )
    run = worker.process(result.handoff, admission=admission)
    assert run.outcome == W.STATE_UNAVAILABLE
    assert run.reason_code == "MODEL_RUNTIME_DEPENDENCY_MISSING"
    assert run.published is False
    assert js.result_count() == 0
    monkeypatch.setattr(W.APPROVED_ADAPTERS, "predict", real_predict)


# --------------------------------------------------------------------------- #
# Discriminator 5-6: wrong crop/model version from the approved path
# --------------------------------------------------------------------------- #
def test_r13_approved_path_wrong_model_version_fails_closed(tmp_path, monkeypatch):
    _masked_cpu_env(monkeypatch)
    clock, service, bs, rs, js, admission, payload, result, ga = _store(tmp_path)

    def wrong_model_predict(crop, image, version=None):
        return {
            "crop_type": "cucumber",
            "predicted_class": "Healthy",
            "raw_predicted_class": "Healthy",
            "rule_label": "healthy",
            "confidence": 0.9,
            "status": "classified",
            "raw_status": "accepted",
            "model_version": "cucumber-model-v9.9.9",
            "model_registry_key": "v1",
            "model_release_status": "development_only_external_validation_pending",
        }

    monkeypatch.setattr(W.APPROVED_ADAPTERS, "predict", wrong_model_predict)
    worker = W.P6InferenceWorker(
        byte_store=bs, receipt_store=rs, job_store=js, clock=clock,
        authority=SUP03.default_authority(), inference_authority=ga,
        predictor=W.ApprovedModelPredictor(), service=service,
        enforce_cpu_policy=False,
    )
    run = worker.process(result.handoff, admission=admission)
    assert run.outcome == W.STATE_TERMINAL_FAILURE
    assert run.reason_code == "PREDICTION_CONTRACT_VIOLATION"
    assert run.published is True
    assert run.result["prediction"] is None
    assert run.execution_class == "ACTUAL_APPROVED_MODEL_EXECUTION"
    assert run.result["execution"]["declared_matches_trusted"] is True


def test_r13_approved_path_wrong_crop_fails_closed(tmp_path, monkeypatch):
    _masked_cpu_env(monkeypatch)
    clock, service, bs, rs, js, admission, payload, result, ga = _store(tmp_path)

    def wrong_crop_predict(crop, image, version=None):
        return dict(SUP03.tomato_prediction())  # crop_type tomato for cucumber req

    monkeypatch.setattr(W.APPROVED_ADAPTERS, "predict", wrong_crop_predict)
    worker = W.P6InferenceWorker(
        byte_store=bs, receipt_store=rs, job_store=js, clock=clock,
        authority=SUP03.default_authority(), inference_authority=ga,
        predictor=W.ApprovedModelPredictor(), service=service,
        enforce_cpu_policy=False,
    )
    run = worker.process(result.handoff, admission=admission)
    assert run.outcome == W.STATE_TERMINAL_FAILURE
    assert run.reason_code == "PREDICTION_CONTRACT_VIOLATION"
    assert run.result["prediction"] is None


# --------------------------------------------------------------------------- #
# Discriminator 7: success through the approved path carries trusted provenance
# --------------------------------------------------------------------------- #
def test_r13_approved_path_success_carries_trusted_provenance(tmp_path, monkeypatch):
    """The approved mode's trusted provenance is loader-digest bound.

    A stubbed approved-wrapper return keeps this test runnable without the
    qualified runtime; the trusted path/provenance contract is what is checked.
    """
    _masked_cpu_env(monkeypatch)
    clock, service, bs, rs, js, admission, payload, result, ga = _store(tmp_path)
    monkeypatch.setattr(W.APPROVED_IMAGES, "read_upload",
                        lambda raw: (object(), {"format": "JPEG", "original_width": 320,
                                                "original_height": 240,
                                                "oriented_width": 320,
                                                "oriented_height": 240}))
    monkeypatch.setattr(W.APPROVED_ADAPTERS, "predict",
                        lambda crop, image: dict(SUP03.cucumber_prediction()))
    worker = W.P6InferenceWorker(
        byte_store=bs, receipt_store=rs, job_store=js, clock=clock,
        authority=SUP03.default_authority(), inference_authority=ga,
        predictor=W.ApprovedModelPredictor(), service=service,
        enforce_cpu_policy=False,
    )
    run = worker.process(result.handoff, admission=admission)
    assert run.outcome == W.STATE_SUCCEEDED, (run.reason_code, run.detail)
    assert run.execution_class == W.EXECUTION_CLASS_REAL
    payload_out = run.result
    assert payload_out["execution_class"] == "ACTUAL_APPROVED_MODEL_EXECUTION"
    assert payload_out["predictor"] == "ApprovedModelPredictor"
    execution = payload_out["execution"]
    assert execution["trusted_execution_path"] == W.EXECUTION_PATH_APPROVED
    assert execution["declared_matches_trusted"] is True
    assert execution["approved_runtime_required"] is True
    assert execution["cpu_policy_required"] is True
    assert execution["synthetic_fixture_opt_in"] is False
    assert execution["execution_mode"] == "approved"
    # Loader digests bind the provenance to the approved wrapper sources.
    digests = execution["loader_digests"]
    assert set(digests) == {"adapters", "images", "registry"}
    for value in digests.values():
        assert isinstance(value, str) and len(value) == 64
    assert digests["adapters"] == (
        "765b8f0edb49e838834d320844d7d98386d3dcde8dde07dc0793d1763af9c9c4"
    )
    assert digests["registry"] == (
        "029d485ecf62c5adbb0cfc60ee27be36c07f2c99038bdeb4e66cff496fb67af4"
    )
    assert digests["images"] == (
        "fdaf1aa3524050a60a1f8ec078d2028d0ec2d35e93717ca07b8bb37ac0e87f3f"
    )


def test_r13_approved_path_loader_digest_binds_actual_code_identity(tmp_path):
    """Loader digests are computed from the real approved wrapper files."""

    digests = W.P6InferenceWorker._loader_digests()
    assert len(digests["adapters"]) == 64
    assert len(digests["registry"]) == 64
    assert len(digests["images"]) == 64
    # Registry path resolves to the repository's model_registry.json.
    assert Path(W.APPROVED_REGISTRY.__file__).name == "registry.py"


# --------------------------------------------------------------------------- #
# Discriminator 8: policy abstention (inconclusive) carries the trusted class
# --------------------------------------------------------------------------- #
def test_r13_policy_abstention_is_inconclusive_not_classified(tmp_path):
    clock, service, bs, rs, js, admission, payload, result, ga = _store(tmp_path)
    inconclusive = SUP03.cucumber_prediction(
        predicted_class=None, raw_predicted_class=None, rule_label=None,
        confidence=0.0, status="inconclusive", raw_status="inconclusive",
    )
    worker = _worker(js, bs, rs, clock, service, ga,
                     predictor=SUP03.FixturePredictor(inconclusive))
    run = worker.process(result.handoff, admission=admission)
    assert run.outcome == W.STATE_INCONCLUSIVE
    assert run.reason_code == "INCONCLUSIVE_MODEL_ABSTENTION"
    assert run.published is True
    assert run.execution_class == "SYNTHETIC_FIXTURE_CONTROL"
    assert run.result["prediction"]["predicted_class"] is None
    assert run.result["execution"]["trusted_execution_path"] == W.EXECUTION_PATH_SYNTHETIC


# --------------------------------------------------------------------------- #
# Causal discriminator: trusting the declared attribute is caught
# --------------------------------------------------------------------------- #
def test_r13_discriminator_trusting_declared_attribute_is_caught(tmp_path):
    """A mutant labelling from `predictor.execution_class` is discriminated."""
    clock, service, bs, rs, js, admission, payload, result, ga = _store(tmp_path)
    spoof = _SpoofPredictor()
    worker = _worker(js, bs, rs, clock, service, ga, predictor=spoof)
    run = worker.process(result.handoff, admission=admission)
    assert run.execution_class == "SYNTHETIC_FIXTURE_CONTROL"
    # Mutant: the pre-correction getattr-based label.
    declared_mutant_label = getattr(spoof, "execution_class", W.EXECUTION_CLASS_FIXTURE)
    assert declared_mutant_label == "ACTUAL_APPROVED_MODEL_EXECUTION"
    assert declared_mutant_label != run.execution_class
    assert run.result["execution"]["declared_matches_trusted"] is False
    # A test asserting `execution_class == REAL` on the mutant label would pass
    # only for the defective code and fail on the corrected payload.
    assert run.result["execution_class"] != declared_mutant_label
