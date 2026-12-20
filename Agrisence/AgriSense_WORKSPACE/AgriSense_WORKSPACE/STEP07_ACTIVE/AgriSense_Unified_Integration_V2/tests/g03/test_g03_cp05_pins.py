"""UX-CP05 P0: the execution must be the pin, the duplicate must be the original record.

Central reviewed the published CP04 sources and named five defects. These are the four that
belong to G03, each stated as the property that must hold rather than as the line that was
changed:

1. inference executes the model the receipt recorded — verified by version *and* artifact
   digests — and fails closed when the pin cannot be executed;
2. a duplicate delivery returns the binding, receipt and inference identity the farm already
   committed, even after the plot's crop session changed;
3. the crop identity is revalidated at the protected receipt boundary, and a binding resolved
   for other ground is refused;
4. the receipt says whether that revalidation happened, so a skipped check is never invisible.
"""
from __future__ import annotations

import os

import pytest

from tests.g03 import _support as S


@pytest.fixture()
def world(tmp_path):
    return S.provision(tmp_path)


def _cycle(lifecycle, binding, *, crop_binding=None, **kwargs):
    ingested = lifecycle.ingest(binding=binding, raw_bytes=S.jpeg_bytes(),
                                crop_binding=crop_binding, **kwargs)
    outcomes = lifecycle.drain(worker_id="cp05-worker")
    return ingested, outcomes, lifecycle.store.result(ingested["job_id"])


def test_the_execution_uses_the_pinned_artifacts_and_refuses_a_registry_that_moved(
        world, tmp_path, monkeypatch):
    """The receipt pinned one artifact set; the registry now pins another. Refuse."""
    from dataclasses import replace

    from services.g03 import pin as pin_module
    from services.g03.constants import MODEL_PIN_DRIFT
    from services.g03.model import load_approved_pin

    lifecycle = S.lifecycle(world, tmp_path, require_actual=False)
    real = load_approved_pin(lifecycle.repo_root, crop="cucumber")
    moved = replace(real, version=real.version + "-reexport",
                    weights_sha256="0" * 64)
    monkeypatch.setattr(pin_module, "load_approved_pin",
                        lambda root, *, crop: moved)
    ingested, outcomes, stored = _cycle(lifecycle, world["binding"])
    assert outcomes and outcomes[0]["state"] == "TERMINAL_FAILURE", outcomes
    payload = (stored or {}).get("payload") or payload_of(lifecycle, ingested)
    assert payload.get("failure_code") == MODEL_PIN_DRIFT
    assert payload.get("execution_class") == "NOT_EXECUTED"
    # the pin it refused is named, so the operator can see which artifact moved
    assert payload["pinned_model"]["version"] == real.version


def payload_of(lifecycle, ingested) -> dict:
    row = lifecycle.store.result(ingested["job_id"]) or {}
    return row.get("payload") or {}


def test_a_binding_that_names_no_pin_authorizes_no_execution(world, tmp_path):
    """A binding whose model block is just a crop name is not a pin, and not a licence."""
    from services.g03.constants import MODEL_PIN_INCOMPLETE

    lifecycle = S.lifecycle(world, tmp_path, require_actual=False)
    bare = dict(S.world_crop_binding(world))
    bare["model"] = {"crop": "cucumber"}
    ingested, outcomes, stored = _cycle(lifecycle, world["binding"], crop_binding=bare)
    assert outcomes and outcomes[0]["state"] == "TERMINAL_FAILURE", outcomes
    payload = (stored or {}).get("payload") or payload_of(lifecycle, ingested)
    assert payload.get("failure_code") == MODEL_PIN_INCOMPLETE


def test_a_duplicate_delivery_returns_the_original_binding_after_the_crop_changed(
        world, tmp_path):
    """The plot now grows tomato; the frame that arrived yesterday was a cucumber."""
    lifecycle = S.lifecycle(world, tmp_path, require_actual=False)
    original = S.world_crop_binding(world, "cucumber")
    first = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes(),
                             crop_binding=original)
    assert first["idempotent"] is False

    later = S.world_crop_binding(world, "tomato", session="control:g03:tomato:later")
    again = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes(),
                             crop_binding=later)
    assert again["idempotent"] is True
    assert again["receipt_id"] == first["receipt_id"]
    assert again["job_id"] == first["job_id"]
    assert again["inference_identity"] == first["inference_identity"]
    # the answer is the record, not this request's resolution
    assert again["crop_binding"]["crop"] == "cucumber"
    assert again["crop_binding"]["crop_session_id"] == original["crop_session_id"]
    assert again["crop_binding"]["binding_digest"] == original["binding_digest"]
    assert again["crop_revalidation"]["revalidated"] is False
    assert again["crop_revalidation"]["reason"] == "DUPLICATE_DELIVERY_ORIGINAL_RECORD"


def test_a_binding_resolved_for_other_ground_is_refused(world, tmp_path):
    from services.g03.constants import CROP_SCOPE_MISMATCH
    from services.g03.errors import G03Refused

    lifecycle = S.lifecycle(world, tmp_path, require_actual=False)
    elsewhere = S.crop_binding("cucumber", farm="farm-b", plot="plot-9")
    with pytest.raises(G03Refused) as refusal:
        lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes(),
                         crop_binding=elsewhere)
    assert refusal.value.code == CROP_SCOPE_MISMATCH
    # nothing was committed: no receipt, no job
    assert lifecycle.store.receipts_without_jobs() == []
    assert lifecycle.store.receipt(job_capture_id(world["binding"])) is None


def job_capture_id(binding) -> str:
    return binding.get("capture_id") or ""


def test_a_crop_session_that_changes_inside_the_receipt_interval_is_refused(
        world, tmp_path):
    """The authoritative read is repeated inside the interval; a different answer refuses."""
    from services.g03.constants import CROP_SESSION_CHANGED
    from services.g03.errors import G03Refused

    lifecycle = S.lifecycle(world, tmp_path, require_actual=False)
    first = S.world_crop_binding(world, "cucumber")
    second = S.world_crop_binding(world, "cucumber", session="control:g03:cucumber:next")
    with pytest.raises(G03Refused) as refusal:
        lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes(),
                         crop_binding=first, crop_revalidator=lambda: second)
    assert refusal.value.code == CROP_SESSION_CHANGED
    assert lifecycle.store.status(job_capture_id(world["binding"]))["reason"] in (
        "NO_ADMITTED_CAPTURE", "INFERENCE_JOB_NOT_REGISTERED")


def test_the_receipt_records_whether_the_crop_was_revalidated(world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path, require_actual=False)
    binding = S.world_crop_binding(world, "cucumber")
    with_revalidation = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes(),
                                        crop_binding=binding,
                                        crop_revalidator=lambda: S.world_crop_binding(
                                            world, "cucumber"))
    assert with_revalidation["crop_revalidation"]["revalidated"] is True
    assert with_revalidation["crop_revalidation"]["crop_session_id"] == binding["crop_session_id"]

    second_root = tmp_path / "second"
    second_root.mkdir(mode=0o700, exist_ok=True)
    other_world = S.provision(second_root)
    other = S.lifecycle(other_world, second_root, name="g03-second", require_actual=False)
    skipped = other.ingest(binding=other_world["binding"], raw_bytes=S.jpeg_bytes(),
                           crop_binding=S.world_crop_binding(other_world, "cucumber"))
    assert skipped["crop_revalidation"] == {
        "revalidated": False, "reason": "NO_AUTHORITATIVE_REVALIDATOR",
        "detail": "this caller supplied a binding without an authority to revalidate it "
                  "against; the receipt records that."}


def test_the_pin_verifier_refuses_a_binding_whose_digests_do_not_match(tmp_path):
    from services.g03.constants import MODEL_PIN_DRIFT
    from services.g03.errors import G03Refused
    from services.g03.pin import pin_from_binding

    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    binding = S.crop_binding("cucumber")
    assert pin_from_binding(binding, root=root).crop == "cucumber"

    binding["model"] = dict(binding["model"], weights_sha256="f" * 64)
    with pytest.raises(G03Refused) as refusal:
        pin_from_binding(binding, root=root)
    assert refusal.value.code == MODEL_PIN_DRIFT
    assert "weights digest differs" in refusal.value.detail
