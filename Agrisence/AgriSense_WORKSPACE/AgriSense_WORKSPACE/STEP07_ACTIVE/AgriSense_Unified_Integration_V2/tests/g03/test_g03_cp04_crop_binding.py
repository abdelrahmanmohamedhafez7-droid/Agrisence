"""UX-CP04-A (F-02) — the crop decides the model, and nothing else may decide the crop.

The defect these controls exist for: G03 defaulted every capture to the cucumber package and the
alert layer labelled every producer fact ``tomato``, so a picture of one crop could be scored by
another crop's weights and attributed to a third. The repair is not a label — it is that the crop
identity is *resolved* from an authoritative crop session, recorded with the receipt, pinned to the
model the registry approves for that crop, and read back by every consumer instead of assumed.

Each control below fails for a different reason:

* tomato is scored by the tomato package and cucumber by the cucumber package, with the confidence
  unit each pin declares (probability vs percent) — never one package wearing the other's name;
* a declared crop that disagrees with the season, a scope with no season, an ended season, and a
  crop the registry does not pin are all refusals, not defaults;
* a capture that recorded no crop (what every pre-CP04 record looks like) keeps its history and is
  never scored, attributed or retro-labelled;
* a season change after the capture does not move the capture's model;
* the binding digest is a function of the recorded facts, and re-deriving it leaves the registry
  and the weights untouched.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3

import pytest

from services.g03 import crop_binding as CB
from services.g03.constants import (CROP_IDENTITY_ABSENT, CROP_IDENTITY_CONFLICT,
                                    CROP_MODEL_UNSUPPORTED, CROP_SESSION_NOT_ACTIVE)
from services.g03.errors import G03Refused
from services.g03.model import ApprovedModelRuntime, load_approved_pin
from tests.g03 import _support as S

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

TOMATO = "tomato"
CUCUMBER = "cucumber"


@pytest.fixture()
def world(tmp_path):
    return S.provision(tmp_path)


def _season(crop: str, *, farm: str = "farm-a", plot: str | None = "plot-1",
            status: str = "ACTIVE", session: str | None = None) -> dict:
    """One authoritative crop session, shaped exactly as G01 returns it."""
    return {"crop_session_id": session or f"cs-control-{crop}-{farm}-{plot}",
            "farm": farm, "plot": plot, "crop": crop, "status": status,
            "started_at": 1_760_000_000}


def _pins() -> dict:
    """The pin facts the API hands to the resolver, read from the real registry."""
    facts = {}
    for crop in (TOMATO, CUCUMBER):
        pin = load_approved_pin(REPO_ROOT, crop=crop)
        facts[crop] = {"version": pin.version, "adapter_type": pin.adapter_type,
                       "implementation": "agrisense/adapters.py",
                       "weights_sha256": pin.weights_sha256,
                       "registry_sha256": pin.registry_sha256,
                       "classes_sha256": pin.classes_sha256,
                       "confidence_unit": pin.confidence_unit,
                       "release_status": pin.release_status}
    return facts


def _resolved(crop: str, *, requested: str | None = None) -> dict:
    return CB.resolve(sessions=[_season(crop)], farm="farm-a", plot="plot-1",
                      requested_crop=requested, registry_crops=(TOMATO, CUCUMBER),
                      approved_pins=_pins())


def _lifecycle(world, tmp_path, crop: str, *, name: str = "g03-cp04"):
    """A lifecycle whose crop provider is the real resolver, not a hand-written dict.

    The controls below need the *recorded* binding to carry the pin's digests and version, which
    is what ``resolve`` produces from the registry and what the capture route stores.
    """
    from services.g03.admission import TrustedClock
    from services.g03.lifecycle import CameraLifecycle

    return CameraLifecycle.open(allocation=world["root"], g03_root=str(tmp_path / name),
                                authority=S.authority(world), clock=TrustedClock(),
                                repo_root=REPO_ROOT, observer=None,
                                require_actual_prediction=True,
                                crop_binding_provider=lambda: _resolved(crop))


def _score(lifecycle, world, *, raw=None) -> dict:
    """Ingest one frame through the real lifecycle and settle its job."""
    result = lifecycle.ingest(binding=world["binding"], raw_bytes=raw or S.jpeg_bytes(noise=11))
    outcomes = lifecycle.drain(worker_id="g03-cp04-worker")
    assert len(outcomes) == 1, outcomes
    row = lifecycle.store.result(result["job_id"])
    return {"capture_id": result["capture_id"], "job_id": result["job_id"],
            "outcome": outcomes[0], "result": row,
            "status": lifecycle.status(result["capture_id"])}


# --------------------------------------------------------------------------- #
# 1. each crop is scored by its own pinned package, in its own confidence unit
# --------------------------------------------------------------------------- #
def test_a_tomato_capture_is_scored_by_the_tomato_package(world, tmp_path):
    lifecycle = _lifecycle(world, tmp_path, TOMATO)
    pin = load_approved_pin(REPO_ROOT, crop=TOMATO)
    scored = _score(lifecycle, world)
    status = scored["status"]

    assert status["crop_binding"]["state"] == CB.BINDING_STATE_BOUND
    assert status["crop_binding"]["crop"] == TOMATO
    assert status["crop_binding"]["model_version"] == pin.version
    assert pin.adapter_type == "tomato_efficientnet_b0"
    assert pin.confidence_unit == "probability"
    assert len(pin.classes) == 10

    row = scored["result"]
    assert row is not None
    payload = row["payload"]
    if row["execution_class"] != "ACTUAL_APPROVED_MODEL_EXECUTION":
        # the honest degraded path: named, with the reason, and no label invented
        assert payload["prediction"]["label"] is None
        assert payload.get("unavailable_reason")
        pytest.skip(f"tomato runtime unavailable here: {payload.get('unavailable_reason')}")

    prediction = payload["prediction"]
    assert prediction["label"] in pin.classes, prediction["label"]
    assert all(str(name).startswith("Tomato___") for name in pin.classes)
    # the unit travels with the result: a probability is not silently read as a percentage
    assert payload["prediction_provenance"]["model_version"] == pin.version
    assert prediction["confidence_unit"] == "probability"
    assert 0.0 <= float(prediction["confidence"]) <= 1.0, prediction["confidence"]
    assert payload["diagnosis_confirmed"] is False


def test_a_cucumber_capture_is_scored_by_the_cucumber_package(world, tmp_path):
    lifecycle = _lifecycle(world, tmp_path, CUCUMBER)
    pin = load_approved_pin(REPO_ROOT, crop=CUCUMBER)
    scored = _score(lifecycle, world)
    status = scored["status"]

    assert status["crop_binding"]["crop"] == CUCUMBER
    assert status["crop_binding"]["model_version"] == pin.version
    assert pin.adapter_type in ("cucumber_hybrid_v1", "python_plugin_v1")
    assert pin.confidence_unit == "percent"

    payload = (scored["result"] or {})["payload"]
    if (scored["result"] or {}).get("execution_class") != "ACTUAL_APPROVED_MODEL_EXECUTION":
        pytest.skip(f"cucumber runtime unavailable here: {payload.get('unavailable_reason')}")
    prediction = payload["prediction"]
    assert prediction["label"] in pin.classes
    assert not str(prediction["label"]).startswith("Tomato___")
    assert prediction["confidence_unit"] == "percent"
    assert 0.0 <= float(prediction["confidence"]) <= 100.0


def test_the_tomato_package_is_never_opened_through_the_cucumber_runtime(world, tmp_path, monkeypatch):
    """Opening a tomato runtime must not construct (or borrow) the cucumber predictor."""
    from services.g03 import model as model_module

    opened: list = []
    original = model_module.CucumberHybrid if hasattr(model_module, "CucumberHybrid") else None

    class _Poisoned:
        def __init__(self, *args, **kwargs):          # pragma: no cover - reached only on a bug
            opened.append("cucumber")
            raise AssertionError("the cucumber runtime was constructed for a tomato pin")

    monkeypatch.setattr(model_module, "CucumberHybrid", _Poisoned, raising=False)
    try:
        runtime = ApprovedModelRuntime.open(REPO_ROOT, crop=TOMATO)
        assert opened == []
        pin = load_approved_pin(REPO_ROOT, crop=TOMATO)
        assert runtime.pin.crop == TOMATO
        assert runtime.pin.adapter_type == "tomato_efficientnet_b0"
        if not pin.runtime_available:
            pytest.skip(f"tomato runtime unavailable here: {pin.missing_modules}")
        prediction = runtime.predict(image_bytes=S.jpeg_bytes(noise=5), pin=pin)
        assert prediction["label"] in pin.classes
        assert prediction["model_version"] == pin.version
    finally:
        if original is not None:
            monkeypatch.setattr(model_module, "CucumberHybrid", original, raising=False)


# --------------------------------------------------------------------------- #
# 2. every way of being unsure about the crop is a refusal
# --------------------------------------------------------------------------- #
def test_a_declared_crop_that_disagrees_with_the_season_is_refused():
    with pytest.raises(G03Refused) as refused:
        _resolved(TOMATO, requested=CUCUMBER)
    assert refused.value.code == CROP_IDENTITY_CONFLICT
    assert "cucumber" in str(refused.value) and "farm-a" in str(refused.value)


def test_a_scope_with_no_season_is_refused_rather_than_assumed():
    with pytest.raises(G03Refused) as refused:
        CB.resolve(sessions=[_season(TOMATO, farm="farm-z", plot="plot-9")],
                   farm="farm-a", plot="plot-1", requested_crop=None,
                   registry_crops=(TOMATO, CUCUMBER), approved_pins=_pins())
    assert refused.value.code == CROP_IDENTITY_ABSENT
    assert "none is assumed" in str(refused.value)


def test_an_ended_season_is_not_attributed_to_a_new_capture():
    with pytest.raises(G03Refused) as refused:
        CB.resolve(sessions=[_season(TOMATO, status="CLOSED")], farm="farm-a", plot="plot-1",
                   requested_crop=None, registry_crops=(TOMATO, CUCUMBER),
                   approved_pins=_pins())
    assert refused.value.code == CROP_SESSION_NOT_ACTIVE


def test_two_active_crops_need_the_caller_to_say_which_one():
    with pytest.raises(G03Refused) as refused:
        CB.resolve(sessions=[_season(TOMATO), _season(CUCUMBER)], farm="farm-a", plot="plot-1",
                   requested_crop=None, registry_crops=(TOMATO, CUCUMBER),
                   approved_pins=_pins())
    assert refused.value.code == CROP_IDENTITY_CONFLICT
    # and naming one of them resolves, rather than being refused as a conflict
    assert CB.resolve(sessions=[_season(TOMATO), _season(CUCUMBER)], farm="farm-a",
                      plot="plot-1", requested_crop=CUCUMBER,
                      registry_crops=(TOMATO, CUCUMBER), approved_pins=_pins())["crop"] == CUCUMBER


def test_a_crop_the_registry_does_not_pin_is_refused():
    with pytest.raises(G03Refused) as refused:
        CB.resolve(sessions=[_season("maize")], farm="farm-a", plot="plot-1",
                   requested_crop=None, registry_crops=(TOMATO, CUCUMBER),
                   approved_pins=_pins())
    assert refused.value.code == CROP_MODEL_UNSUPPORTED
    # and a crop the registry names but no pin can be read for is refused by its own code
    with pytest.raises(G03Refused) as unapproved:
        CB.resolve(sessions=[_season(CUCUMBER)], farm="farm-a", plot="plot-1",
                   requested_crop=None, registry_crops=(TOMATO, CUCUMBER),
                   approved_pins={TOMATO: _pins()[TOMATO]})
    assert unapproved.value.code == "MODEL_NOT_APPROVED"


# --------------------------------------------------------------------------- #
# 3. a capture that recorded no crop keeps its history and is never scored
# --------------------------------------------------------------------------- #
def _forget_crop_row(store, capture_id: str) -> None:
    """Remove the crop row: what every capture admitted before CP04-A actually looks like.

    This is a fault injection into durable state, not a substitute for the boundary: the row is
    deleted the way an older writer would have left it absent, and the code under test is the same
    code that reads it in production.
    """
    connection = sqlite3.connect(store.db_path)
    try:
        connection.execute("DELETE FROM g03_capture_crop WHERE capture_id=?", (capture_id,))
        connection.commit()
    finally:
        connection.close()


def test_a_legacy_unbound_capture_is_not_scored_or_attributed(world, tmp_path):
    lifecycle = _lifecycle(world, tmp_path, TOMATO)
    result = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes(noise=11))
    capture_id = result["capture_id"]

    # the old writer never recorded a crop: the receipt and the stored frame are still there,
    # the crop identity is not. Inference then has nothing it may score the frame with.
    _forget_crop_row(lifecycle.store, capture_id)

    # 1. the durable record it already has is preserved, and now reads as unbound
    status = lifecycle.status(capture_id)
    assert status["crop_binding"]["state"] == "UNBOUND"
    assert status["crop_binding"]["crop"] is None
    assert lifecycle.store.receipt(capture_id)["receipt_id"] == result["receipt_id"]

    # 2. it cannot be scored: the job settles unavailable, and the reason is the missing crop
    outcomes = lifecycle.drain(worker_id="g03-cp04-worker-2")
    assert outcomes, "the legacy capture's job must settle, not vanish"
    assert outcomes[0]["state"] == "UNAVAILABLE_OR_DEGRADED", outcomes
    job = lifecycle.store.job(result["job_id"])
    assert job["state"] == "UNAVAILABLE_OR_DEGRADED"
    assert str(job.get("last_reason") or "").startswith(CROP_IDENTITY_ABSENT), job
    settled = lifecycle.status(capture_id)
    assert settled["state"] == "unavailable"
    assert str(settled["reason"]).startswith(CROP_IDENTITY_ABSENT), settled
    assert settled["label"] is None and settled["confidence"] is None

    # 3. G04 reads the absence instead of inventing a crop for it
    from services.g04.facts import AllocationScope, g03_capture_evidence, g03_facts

    evidence = g03_capture_evidence(lifecycle.store.root, capture_id)
    assert evidence is not None, lifecycle.store.root
    assert evidence["crop_binding"]["state"] == "UNBOUND"
    assert evidence["crop_binding"]["crop"] is None
    assert "g03_capture_crop" in evidence["derived_from"]
    facts = g03_facts(evidence, allocation=AllocationScope(tenant_id="tenant-a",
                                                           crop_id="tomato",
                                                           device_id="device-1"))
    assert facts, evidence
    provenance = facts[0].provenance
    assert provenance["crop"] is None
    assert provenance["crop_provenance_absent"] is True
    assert provenance["crop_conflict"] is False
    # the scope's crop is recorded beside it, never substituted for the capture's
    assert provenance["allocation_crop"] == "tomato"


# --------------------------------------------------------------------------- #
# 4. changing the season does not move the capture's model
# --------------------------------------------------------------------------- #
def test_the_capture_keeps_its_model_after_the_farm_changes_crop(world, tmp_path):
    from services.g03.admission import TrustedClock
    from services.g03.lifecycle import CameraLifecycle

    seasons = {"crop": TOMATO}
    lifecycle = CameraLifecycle.open(allocation=world["root"], g03_root=str(tmp_path / "g03-x"),
                                     authority=S.authority(world), clock=TrustedClock(),
                                     repo_root=REPO_ROOT, observer=None,
                                     require_actual_prediction=True,
                                     crop_binding_provider=lambda: _resolved(seasons["crop"]))
    scored = _score(lifecycle, world)
    capture_id = scored["capture_id"]
    binding_before = lifecycle.store.crop_binding(capture_id)
    digest_before = binding_before["binding_digest"]
    tomato_version = load_approved_pin(REPO_ROOT, crop=TOMATO).version
    assert binding_before["crop"] == TOMATO

    # the ground is sown with cucumber: the scope's season really did change
    seasons["crop"] = CUCUMBER
    assert _resolved(CUCUMBER)["crop"] == CUCUMBER

    # the capture that was already taken keeps the crop and the model it was taken under
    after = lifecycle.store.crop_binding(capture_id)
    assert after == binding_before
    assert after["binding_digest"] == digest_before
    assert after["crop"] == TOMATO
    assert after["model"]["version"] == tomato_version
    status = lifecycle.status(capture_id)
    assert status["crop_binding"]["crop"] == TOMATO
    assert status["crop_binding"]["model_version"] == tomato_version

    # and its recorded prediction, if it produced one, is attributed to the tomato package
    payload = (scored["result"] or {}).get("payload") or {}
    if payload.get("prediction", {}).get("label") is not None:
        assert payload["prediction_provenance"]["model_version"] == tomato_version
        assert not str(payload["prediction"]["label"]).startswith(
            ("Anthracnose", "Bacterial_Wilt", "Downy_Mildew", "Powdery_Mildew"))


# --------------------------------------------------------------------------- #
# 5. the binding is a function of the facts, and the artifacts are untouched
# --------------------------------------------------------------------------- #
def test_the_binding_digest_covers_the_recorded_facts_and_the_artifacts_are_unchanged(
        world, tmp_path):
    import rfc8785

    weights = os.path.join(REPO_ROOT, "models", "tomato", "v1", "best_finetuned_model.pth")
    with open(weights, "rb") as handle:
        weights_before = hashlib.sha256(handle.read()).hexdigest()
    registry_path = os.path.join(REPO_ROOT, "model_registry.json")
    with open(registry_path, "rb") as handle:
        registry_before = hashlib.sha256(handle.read()).hexdigest()

    binding = _resolved(TOMATO)
    assert binding["binding_digest"] == hashlib.sha256(
        rfc8785.dumps({k: v for k, v in binding.items() if k != "binding_digest"})).hexdigest()

    # every recorded fact is inside the digest: change one and the digest changes
    tampered = json.loads(json.dumps(binding))
    tampered["model"]["version"] = "tomato-model-v0.0.0-substituted"
    assert hashlib.sha256(rfc8785.dumps({k: v for k, v in tampered.items()
                                         if k != "binding_digest"})).hexdigest() != \
        binding["binding_digest"]

    lifecycle = _lifecycle(world, tmp_path, TOMATO)
    recorded = _score(lifecycle, world)
    stored = lifecycle.store.crop_binding(recorded["capture_id"])
    assert stored["model"]["weights_sha256"] == load_approved_pin(
        REPO_ROOT, crop=TOMATO).weights_sha256
    assert stored["diagnosis_confirmed"] is False
    assert stored["physical_capture_claimed"] is False

    with open(weights, "rb") as handle:
        assert hashlib.sha256(handle.read()).hexdigest() == weights_before
    with open(registry_path, "rb") as handle:
        assert hashlib.sha256(handle.read()).hexdigest() == registry_before
