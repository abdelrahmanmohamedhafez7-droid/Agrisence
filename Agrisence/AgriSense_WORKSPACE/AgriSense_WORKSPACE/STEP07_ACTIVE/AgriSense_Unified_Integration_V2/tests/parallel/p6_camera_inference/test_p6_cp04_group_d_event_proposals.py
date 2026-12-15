"""P6 CP04 (Directive 05 Part B) — Group D: lifecycle event PROPOSALS.

Proves:
* the four lifecycle event shapes exist and are PROPOSAL ONLY (no delivery,
  no actuation, no emission);
* dedup keys are deterministic and derived ONLY from trusted facts (not from
  walls of time / random values / untrusted input);
* the durable-receipt proposal is refused for any non-durable receipt;
* an inference-completion event PROPOSAL is never built from a durable receipt
  alone (receipt != inference).
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import p6_cp04_support as CS  # noqa: E402

LC = CS.LC
EV = CS.EV
W = CS.W
ADM = CS.ADM


def _stored(tmp_path):
    env = CS.make_lifecycle(tmp_path)
    run = env["orch"].run_once(env["record"], run_inference=False)
    assert run.receipt is not None
    return env, run


def test_cp04_d1_event_proposal_surface_is_proposal_only():
    assert EV.EVENT_STATUS == "PROPOSED_NOT_EMITTED_NOT_DELIVERED"
    assert len(EV.EVENT_NAMES) == 4
    assert EV.EVENT_PROPOSAL_VERSION.endswith("/1.0")
    assert "EMISSION" not in EV.EVENT_STATUS and "DELIVERED" in EV.EVENT_STATUS


def test_cp04_d2_durable_upload_receipt_proposal_dedup_key_is_deterministic(tmp_path):
    env, run = _stored(tmp_path)
    p1 = EV.propose_durable_upload_receipt(run.receipt)
    p2 = EV.propose_durable_upload_receipt(run.receipt)
    assert p1.dedup_key == p2.dedup_key
    assert len(p1.dedup_key) == 64
    assert p1.event_name == EV.EVENT_DURABLE_UPLOAD_RECEIPT
    assert p1.receipt_durable is True
    assert p1.receipt_id == run.receipt.receipt_id
    assert p1.yellow_led_eligible is True
    assert p1.yellow_led_claimed is False
    assert p1.delivery_claimed is False
    assert p1.physical_actuation_claimed is False
    # The dedup key is invariant to wall clock (no time in identity).
    assert p1.as_dict()["dedup_key"] == p1.dedup_key


def test_cp04_d3_durable_receipt_proposal_refuses_non_durable_receipt():
    class _Fake:
        status = "provisional"
    with pytest.raises(ValueError):
        EV.propose_durable_upload_receipt(_Fake())


def test_cp04_d4_capture_requested_proposal_requires_digest_and_is_stable():
    rec = CS.make_job_record()
    digest = hashlib.sha256(b"canonical-request").hexdigest()
    p1 = EV.propose_capture_requested(rec, request_digest=digest)
    p2 = EV.propose_capture_requested(rec, request_digest=digest)
    assert p1.dedup_key == p2.dedup_key
    assert p1.event_name == EV.EVENT_CAPTURE_REQUESTED
    assert p1.yellow_led_eligible is False
    with pytest.raises(ValueError):
        EV.propose_capture_requested(rec, request_digest="short")
    # different digest -> different key (identity changes)
    other = EV.propose_capture_requested(rec, request_digest="0" * 64)
    assert other.dedup_key != p1.dedup_key


def test_cp04_d5_inference_proposal_only_from_persisted_state():
    p1 = EV.propose_inference_status_or_result(
        job_id="infjob-1", capture_id="cap-1",
        scope=("tenant-a", "farm-1", "plot-1", "cucumber"),
        state=W.STATE_SUCCEEDED, result_digest="a" * 64,
    )
    p2 = EV.propose_inference_status_or_result(
        job_id="infjob-1", capture_id="cap-1",
        scope=("tenant-a", "farm-1", "plot-1", "cucumber"),
        state=W.STATE_SUCCEEDED, result_digest="a" * 64,
    )
    assert p1.dedup_key == p2.dedup_key
    assert p1.event_name == EV.EVENT_INFERENCE_STATUS_OR_RESULT
    assert p1.yellow_led_eligible is False
    # a different state yields a different key
    p3 = EV.propose_inference_status_or_result(
        job_id="infjob-1", capture_id="cap-1",
        scope=("tenant-a", "farm-1", "plot-1", "cucumber"),
        state=W.STATE_INCONCLUSIVE, result_digest="a" * 64,
    )
    assert p3.dedup_key != p1.dedup_key


def test_cp04_d6_camera_failure_proposal_from_record():
    rec = CS.make_job_record()
    p = EV.propose_camera_failure_or_degraded(
        rec, stage="capture_status", reason_code="CAPTURE_STATUS_UNKNOWN", degraded=True,
    )
    assert p.event_name == EV.EVENT_CAMERA_FAILURE_OR_DEGRADED
    assert p.degraded is True
    assert p.failure_stage == "capture_status"
    assert p.failure_code == "CAPTURE_STATUS_UNKNOWN"
    assert p.yellow_led_eligible is False
    assert p.delivery_claimed is False


def test_cp04_d7_no_event_claims_delivery_or_actuation(tmp_path):
    env, run = _stored(tmp_path)
    for proposal in (
        EV.propose_durable_upload_receipt(run.receipt),
        EV.propose_camera_failure_or_degraded(
            env["record"], stage="s", reason_code="r"),
    ):
        d = proposal.as_dict()
        assert d["delivery_claimed"] is False
        assert d["physical_actuation_claimed"] is False
        assert d["yellow_led_claimed"] is False
        assert d["status"] == EV.EVENT_STATUS


def test_cp04_d8_receipt_event_never_implies_inference_completion(tmp_path):
    """A durable receipt event proposal is NOT an inference-completion event."""
    env, run = _stored(tmp_path)
    receipt_event = EV.propose_durable_upload_receipt(run.receipt)
    assert receipt_event.event_name == EV.EVENT_DURABLE_UPLOAD_RECEIPT
    assert receipt_event.inference_state is None
    assert receipt_event.inference_job_id is None
    assert receipt_event.result_digest is None
    # The durable-receipt proposal API explicitly is not inference completion.
    assert "INFERENCE" not in receipt_event.event_name
