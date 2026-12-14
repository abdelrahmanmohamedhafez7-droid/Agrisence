"""P6 CP02 — proposal-only surfaces: retention interface and P7 receipt event.

These tests prove the proposals make NO execution/delivery/actuation claim.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import p6_cp02_support as SUP  # noqa: E402
from scripts.parallel.p6_camera_inference import p6_retention_proposal as RET  # noqa: E402
from scripts.parallel.p6_camera_inference import p6_p7_event_proposal as EVT  # noqa: E402


def test_retention_is_proposal_only_and_never_executes():
    outcome = RET.retention_execution_is_not_available()
    assert outcome.eligible is False
    assert outcome.reason_code == "RETENTION_NOT_IMPLEMENTED_PROPOSAL_ONLY"
    assert RET.RETENTION_STATUS == "PROPOSED_NOT_IMPLEMENTED_NOT_AUTHORIZED"
    assert "NOT_AUTHORIZED" in RET.RETENTION_STATUS
    classification, rule = RET.narrow_orphan_candidates_are_report_only()
    assert classification == "READ_ONLY_REPORT"
    assert "ever deleted" in rule


def test_retention_policy_proposal_requires_owner_approval():
    policy = RET.RetentionPolicyProposal(
        policy_version="ret-v1", tenant_id="t", farm_id="f", plot_id="p", crop="cucumber",
        receipt_retention_seconds=86400, byte_retention_seconds=86400,
    )
    assert policy.require_owner_approval is True
    assert policy.require_absent_active_reference is True


def test_p7_event_proposal_from_durable_receipt_makes_no_delivery_claim(tmp_path):
    service, bs, rs, root = SUP.make_service(tmp_path)
    admission = SUP.make_admission()
    raw = SUP.generate_valid_jpeg()
    env = SUP.make_upload_envelope(
        raw, version=SUP.F01.PROTOCOL_VERSION_V2,
        capture_id=admission.capture_id, node_id=admission.context.node_id,
        boot_id=admission.context.boot_id, session_id=admission.context.session_id,
        binding_revision=admission.context.binding_revision,
    )
    result = service.ingest(env, raw, admission=admission)
    assert result.accepted is True
    event = EVT.build_durable_receipt_event_proposal(result.receipt)
    assert event.event_version == EVT.EVENT_PROPOSAL_VERSION
    assert event.status == EVT.EVENT_STATUS
    assert event.event_name == "G03.IMAGE_UPLOAD.DURABLE_RECEIPT"
    assert event.receipt_id == result.receipt.receipt_id
    assert event.durable is True
    assert event.inference_state == "NOT_STARTED"
    # No delivery / actuation / LED claims.
    assert event.delivery_claimed is False
    assert event.physical_actuation_claimed is False
    assert event.yellow_led_claimed is False
    assert "PROPOSED" in event.status and "NOT_EMITTED" in event.status


def test_p7_event_proposal_requires_a_durable_receipt():
    class FakeReceipt:
        status = "pending"
    with pytest.raises(ValueError):
        EVT.build_durable_receipt_event_proposal(FakeReceipt())
