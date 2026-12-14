"""P6 CP03 (Directive 04) — Group A: handoff consumption + authoritative revalidation.

The CP03 worker consumes `p6-cp03-handoff/1.0` but NEVER trusts it: the
authoritative receipt and bytes are re-read through CP02 `read_scoped_bytes`
(authority-derived scope), compared field-by-field with the handoff, the exact
bytes are re-validated with the approved decoder, and the model pin must equal
the active registry entry. Any divergence fails closed and registers NO job.

Evidence tier: ACTUAL_ISOLATED_IMPLEMENTATION with SYNTHETIC_FIXTURE_CONTROL
prediction doubles (no real model is executed in this group).
"""

from __future__ import annotations

import copy
import hashlib
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import p6_cp03_support as SUP03  # noqa: E402

W = SUP03.W
SUP = SUP03.SUP
STORE = SUP03.STORE
ADM = SUP03.ADM


def _ingested(tmp_path, **admission_kwargs):
    service, bs, rs, js, root = SUP03.make_store(tmp_path)
    admission, payload, result = SUP03.ingest_valid(service, **admission_kwargs)
    assert result.accepted is True, (result.reason_code, result.detail)
    worker = W.P6InferenceWorker(
        byte_store=bs, receipt_store=rs, job_store=js, clock=SUP.make_clock(),
        authority=SUP03.default_authority(), predictor=SUP03.FixturePredictor(),
        service=service, enforce_cpu_policy=False,
    )
    return service, bs, rs, js, root, admission, payload, result, worker


# --------------------------------------------------------------------------- #
# Positive path: handoff accepted only after authoritative revalidation
# --------------------------------------------------------------------------- #
def test_cp03_group_a_valid_handoff_accepted_with_full_revalidation(tmp_path):
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    assert result.handoff["handoff_version"] == "p6-cp03-handoff/1.0"
    acc = worker.accept_handoff(result.handoff, admission=admission)
    assert acc.accepted is True, (acc.reason_code, acc.detail)
    assert acc.created is True
    assert acc.job.state == W.STATE_PENDING
    assert acc.job.terminal is False
    assert acc.job.attempt == 0 and acc.job.fencing_token == 0
    assert acc.job.receipt_id == result.receipt.receipt_id
    assert acc.job.capture_id == admission.capture_id
    assert acc.job.scope == admission.scope.as_tuple()
    assert acc.job.bytes_sha256 == hashlib.sha256(payload).hexdigest()
    assert acc.job.byte_length == len(payload)
    assert acc.job.expected_model_version == "cucumber-model-v1.0.0"
    rv = acc.revalidation
    assert rv["authoritative_reread"] is True
    assert rv["receipt_verified"] is True
    assert rv["jpeg_revalidated"] is True
    assert rv["decoder"]["approved"] is True
    assert rv["strict_probe"]["abi_ok"] is True
    assert rv["strict_probe"]["library_sha256"] == (
        "cc04bc42fd6296e81d24d13955fb95bd829624f6c74105eaf4a7fcf2ce42e048"
    )
    assert rv["jpeg_revalidated"] is True
    assert "bytes_sha256" in rv["handoff_fields_verified"]
    assert "scope" in rv["handoff_fields_verified"]


def test_cp03_group_a_rereads_bytes_via_read_scoped_bytes(tmp_path):
    """The handoff's own digest/length are never used as the byte source."""
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    calls = []
    real_read = service.read_scoped_bytes

    def spy(**kwargs):
        calls.append(kwargs)
        return real_read(**kwargs)

    service.read_scoped_bytes = spy  # type: ignore[method-assign]
    acc = worker.accept_handoff(result.handoff, admission=admission)
    assert acc.accepted is True, (acc.reason_code, acc.detail)
    assert len(calls) == 1
    assert calls[0]["receipt_id"] == result.handoff["receipt_id"]
    assert calls[0]["admission"] is admission
    # The worker's service reads bytes; no other byte source exists.
    assert calls[0].get("capture_id") is None


def test_cp03_group_a_handoff_rejected_fail_closed_registers_no_job(tmp_path):
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    before_jobs = js.job_count()
    bad = copy.deepcopy(result.handoff)
    bad["handoff_version"] = "p6-cp03-handoff/9.9"
    acc = worker.accept_handoff(bad, admission=admission)
    assert acc.accepted is False and acc.reason_code == "HANDOFF_INVALID"
    assert js.job_count() == before_jobs


# --------------------------------------------------------------------------- #
# Handoff shape / classification gates
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "field,value,expected",
    [
        ("handoff_version", "p6-cp03-handoff/0.9", "HANDOFF_INVALID"),
        ("handoff_version", None, "HANDOFF_INVALID"),
        ("classification", "EXECUTED", "HANDOFF_INVALID"),
        ("classification", None, "HANDOFF_INVALID"),
        ("inference_state", "COMPLETED", "HANDOFF_CARRIES_INFERENCE_STATE"),
        ("inference_state", None, "HANDOFF_CARRIES_INFERENCE_STATE"),
        ("receipt_status", "pending", "HANDOFF_INVALID"),
        ("receipt_status", "provisional", "HANDOFF_INVALID"),
        ("receipt_identity_policy", "p6-receipt-identity/0.1", "HANDOFF_INVALID"),
        ("receipt_identity_fields", ["scope"], "HANDOFF_INVALID"),
        ("requires_worker_revalidation", [], "HANDOFF_INVALID"),
        ("requires_worker_revalidation", None, "HANDOFF_INVALID"),
    ],
)
def test_cp03_group_a_handoff_shape_gates(tmp_path, field, value, expected):
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    bad = copy.deepcopy(result.handoff)
    bad[field] = value
    acc = worker.accept_handoff(bad, admission=admission)
    assert acc.accepted is False
    assert acc.reason_code == expected, (field, value, acc.reason_code)
    assert js.job_count() == 0


@pytest.mark.parametrize(
    "field,value",
    [
        ("predicted_class", "Healthy"),
        ("raw_predicted_class", "Healthy"),
        ("confidence", 0.99),
        ("prediction", {"predicted_class": "Healthy"}),
        ("predictions", []),
        ("result", {}),
        ("results", []),
        ("rule_label", "healthy"),
        ("label", "Healthy"),
        ("class", "Healthy"),
        ("probabilities", [0.1, 0.9]),
        ("result_digest", "0" * 64),
        ("terminal_result", {}),
    ],
)
def test_cp03_group_a_handoff_carrying_inference_result_rejected(tmp_path, field, value):
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    bad = copy.deepcopy(result.handoff)
    bad[field] = value
    acc = worker.accept_handoff(bad, admission=admission)
    assert acc.accepted is False
    assert acc.reason_code == "HANDOFF_CARRIES_INFERENCE_RESULT", (field, acc.reason_code)
    assert js.job_count() == 0


def test_cp03_group_a_handoff_not_a_dict_rejected(tmp_path):
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    for bad in (None, "handoff", [], 42):
        acc = worker.accept_handoff(bad, admission=admission)
        assert acc.accepted is False and acc.reason_code == "HANDOFF_INVALID"
    assert js.job_count() == 0


@pytest.mark.parametrize("bad_ref", ["", "../escape", "a" * 300, "bad ref", "rcpt\n"])
def test_cp03_group_a_unbounded_handoff_refs_rejected(tmp_path, bad_ref):
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    for field in ("receipt_id", "capture_id"):
        bad = copy.deepcopy(result.handoff)
        bad[field] = bad_ref
        acc = worker.accept_handoff(bad, admission=admission)
        assert acc.accepted is False
        assert acc.reason_code == "HANDOFF_INVALID", (field, bad_ref, acc.reason_code)


# --------------------------------------------------------------------------- #
# Authority / admission gates
# --------------------------------------------------------------------------- #
def test_cp03_group_a_missing_admission_or_authority_rejected(tmp_path):
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    acc = worker.accept_handoff(result.handoff, admission=None)
    assert acc.accepted is False and acc.reason_code == "NO_TRUSTED_ADMISSION_CONTEXT"
    acc2 = worker.accept_handoff(result.handoff, admission=admission, authority="NOT_AN_AUTHORITY")
    assert acc2.accepted is False and acc2.reason_code == "NO_TRUSTED_AUTHORITY"
    acc3 = worker.accept_handoff(result.handoff, admission=object())
    assert acc3.accepted is False and acc3.reason_code == "NO_TRUSTED_ADMISSION_CONTEXT"
    assert js.job_count() == 0


def test_cp03_group_a_revoked_lease_blocks_authoritative_read(tmp_path):
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    authority = SUP03.default_authority()
    authority.revoke_lease("lease-1")
    acc = worker.accept_handoff(result.handoff, admission=admission, authority=authority)
    assert acc.accepted is False
    assert acc.reason_code == "AUTHORITATIVE_READ_REFUSED"
    assert "AUTHORIZATION_REVOKED" in acc.detail
    assert js.job_count() == 0


def test_cp03_group_a_expired_authority_blocks_authoritative_read(tmp_path):
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    late_clock = SUP.make_clock("2026-12-14T12:15:00Z")  # capture expired 12:10
    worker.clock = late_clock
    worker.service = SUP03.SVC.P6UploadIngestionService(
        byte_store=bs, receipt_store=rs, clock=late_clock, authority=SUP03.default_authority()
    )
    acc = worker.accept_handoff(result.handoff, admission=admission)
    assert acc.accepted is False
    assert acc.reason_code == "AUTHORITATIVE_READ_REFUSED"
    assert "CAPTURE_EXPIRED" in acc.detail
    assert js.job_count() == 0


def test_cp03_group_a_unknown_receipt_refused(tmp_path):
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    bad = copy.deepcopy(result.handoff)
    bad["receipt_id"] = "rcpt-UNKNOWN"
    acc = worker.accept_handoff(bad, admission=admission)
    assert acc.accepted is False
    assert acc.reason_code == "AUTHORITATIVE_READ_REFUSED"
    assert "RECEIPT_NOT_FOUND" in acc.detail
    assert js.job_count() == 0


def test_cp03_group_a_admission_for_other_capture_blocks(tmp_path):
    """A valid receipt id is not readable under an admission for another capture."""
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    other = SUP.make_admission(capture_id="cap-OTHER", expected_job_id="job-1")
    acc = worker.accept_handoff(result.handoff, admission=other)
    assert acc.accepted is False
    assert acc.reason_code == "AUTHORITATIVE_READ_REFUSED"
    assert js.job_count() == 0


# --------------------------------------------------------------------------- #
# Field-by-field comparison against the authoritative receipt
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "field,mutated,expected_field",
    [
        ("capture_id", "cap-1-tampered", "capture_id"),
        ("job_id", "job-9", "job_id"),
        ("lease_id", "lease-9", "lease_id"),
        ("node_id", "cam-9", "node_id"),
        ("boot_id", "cb9", "boot_id"),
        ("binding_revision", 9, "binding_revision"),
        ("protocol_version", "f01-msg/3.0", "protocol_version"),
        ("image_contract_version", "f01-msg/1.0", "image_contract_version"),
        ("media_type", "image/png", "media_type"),
        ("bytes_sha256", "0" * 64, "bytes_sha256"),
        ("byte_length", 12345, "byte_length"),
        ("protected_object_key", "objects/x/y.jpg", "protected_object_key"),
        ("authority_id", "SOME_OTHER_AUTHORITY", "authority_id"),
    ],
)
def test_cp03_group_a_handoff_receipt_field_mismatch_rejected(
    tmp_path, field, mutated, expected_field,
):
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    bad = copy.deepcopy(result.handoff)
    bad[field] = mutated
    acc = worker.accept_handoff(bad, admission=admission)
    assert acc.accepted is False
    assert acc.reason_code == "HANDOFF_RECEIPT_MISMATCH", (field, acc.reason_code)
    assert expected_field in acc.detail.split("fields: ")[-1].split(", ")
    assert js.job_count() == 0


def test_cp03_group_a_handoff_scope_tamper_rejected(tmp_path):
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    for field, value in (
        ("tenant_id", "tenant-z"),
        ("farm_id", "farm-z"),
        ("plot_id", "plot-z"),
        ("crop", "tomato"),
    ):
        bad = copy.deepcopy(result.handoff)
        bad["scope"][field] = value
        acc = worker.accept_handoff(bad, admission=admission)
        assert acc.accepted is False
        assert acc.reason_code == "HANDOFF_RECEIPT_MISMATCH", (field, acc.reason_code)
        assert "scope" in acc.detail


def test_cp03_group_a_multiple_mismatches_all_named(tmp_path):
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    bad = copy.deepcopy(result.handoff)
    bad["node_id"] = "cam-x"
    bad["byte_length"] = 1
    acc = worker.accept_handoff(bad, admission=admission)
    assert acc.accepted is False
    assert acc.reason_code == "HANDOFF_RECEIPT_MISMATCH"
    tail = acc.detail.split("fields: ")[-1].split(", ")
    assert "node_id" in tail and "byte_length" in tail


# --------------------------------------------------------------------------- #
# Model pin revalidation against the active registry
# --------------------------------------------------------------------------- #
def test_cp03_group_a_model_pin_mismatch_rejected(tmp_path):
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    bad = copy.deepcopy(result.handoff)
    bad["expected_model_version"] = "cucumber-model-v9.9.9"
    acc = worker.accept_handoff(bad, admission=admission)
    assert acc.accepted is False
    assert acc.reason_code == "HANDOFF_MODEL_VERSION_MISMATCH"
    assert js.job_count() == 0


def test_cp03_group_a_missing_model_pin_rejected(tmp_path):
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    bad = copy.deepcopy(result.handoff)
    bad["expected_model_version"] = None
    acc = worker.accept_handoff(bad, admission=admission)
    assert acc.accepted is False
    assert acc.reason_code == "HANDOFF_MODEL_VERSION_MISMATCH"
    assert js.job_count() == 0


def test_cp03_group_a_lane_registry_pin_mismatch_rejected(tmp_path, monkeypatch):
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    monkeypatch.setitem(ADM.REGISTRY_ACTIVE_VERSIONS, "cucumber", "cucumber-model-v0.0.0")
    acc = worker.accept_handoff(result.handoff, admission=admission)
    assert acc.accepted is False
    assert acc.reason_code == "MODEL_VERSION_NOT_REGISTRY_ACTIVE"
    assert js.job_count() == 0


# --------------------------------------------------------------------------- #
# Deterministic job identity (independent of clock / worker / process)
# --------------------------------------------------------------------------- #
def test_cp03_group_a_job_identity_is_deterministic_and_clock_independent(tmp_path):
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    receipt = result.receipt
    job_id_1, sha_1 = W.deterministic_job_id(receipt, "cucumber-model-v1.0.0")
    job_id_2, sha_2 = W.deterministic_job_id(receipt, "cucumber-model-v1.0.0")
    assert job_id_1 == job_id_2 and sha_1 == sha_2
    assert job_id_1 == f"{W.JOB_ID_PREFIX}{sha_1}"
    assert job_id_1.startswith("infjob-") and len(job_id_1) == len("infjob-") + 64
    # Different model pin -> different job id.
    job_id_3, sha_3 = W.deterministic_job_id(receipt, "cucumber-model-v2.0.0")
    assert job_id_3 != job_id_1 and sha_3 != sha_1
    # Independent worker instance + independent store at another clock/node
    # produces the SAME job id from the same receipt.
    other = W.P6InferenceWorker(
        byte_store=bs, receipt_store=rs, job_store=js, clock=SUP.make_clock("2026-12-14T12:05:00Z"),
        authority=SUP03.default_authority(), predictor=SUP03.FixturePredictor(),
        enforce_cpu_policy=False, worker_id="worker-other",
    )
    acc = other.accept_handoff(result.handoff, admission=admission)
    assert acc.accepted is True
    assert acc.job.job_id == job_id_1
    assert acc.created is True
    # Second acceptance from the independent worker is the identical existing job.
    acc2 = worker.accept_handoff(result.handoff, admission=admission)
    assert acc2.accepted is True and acc2.created is False
    assert acc2.job.job_id == job_id_1
    assert js.job_count() == 1


def test_cp03_group_a_duplicate_acceptance_does_not_create_second_job(tmp_path):
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    first = worker.accept_handoff(result.handoff, admission=admission)
    second = worker.accept_handoff(result.handoff, admission=admission)
    assert first.created is True and second.created is False
    assert first.job.job_id == second.job.job_id
    assert js.job_count() == 1
    assert js.result_count() == 0


def test_cp03_group_a_process_rejects_bad_handoff_without_state_change(tmp_path):
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    bad = copy.deepcopy(result.handoff)
    bad["classification"] = "EXECUTED"
    run = worker.process(bad, admission=admission)
    assert run.outcome == "REJECTED" and run.reason_code == "HANDOFF_INVALID"
    assert run.published is False and run.job_id is None
    assert js.job_count() == 0 and js.result_count() == 0
