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
    clock = SUP03._ListClock()
    service, bs, rs, js, root = SUP03.make_store(tmp_path, clock=clock)
    admission, payload, result = SUP03.ingest_valid(service, **admission_kwargs)
    assert result.accepted is True, (result.reason_code, result.detail)
    authority = SUP03.default_authority()
    inference_authority = SUP03.default_inference_authority(result.receipt)
    worker = W.P6InferenceWorker(
        byte_store=bs, receipt_store=rs, job_store=js, clock=clock,
        authority=authority, inference_authority=inference_authority,
        predictor=SUP03.FixturePredictor(),
        service=service, enforce_cpu_policy=False,
        execution_mode=W.EXECUTION_MODE_SYNTHETIC, permit_synthetic_fixture=True,
    )
    return service, bs, rs, js, root, admission, payload, result, worker


def _worker_for(service, bs, rs, js, clock, inference_authority):
    """Construct a worker bound to the authority being exercised."""
    return W.P6InferenceWorker(
        byte_store=bs, receipt_store=rs, job_store=js, clock=clock,
        authority=SUP03.default_authority(), inference_authority=inference_authority,
        predictor=SUP03.FixturePredictor(), service=service, enforce_cpu_policy=False,
        execution_mode=W.EXECUTION_MODE_SYNTHETIC, permit_synthetic_fixture=True,
    )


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
    """The handoff's own digest/length are never used as the byte source.

    Directive 05 (P6-R11): the reread goes through the worker-specific
    inference-grant seam (`read_bytes_for_inference`), authorized by the
    owner inference grant — not by the upload admission.
    """
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    calls = []
    real_read = service.read_bytes_for_inference

    def spy(**kwargs):
        calls.append(kwargs)
        return real_read(**kwargs)

    service.read_bytes_for_inference = spy  # type: ignore[method-assign]
    acc = worker.accept_handoff(result.handoff, admission=admission)
    assert acc.accepted is True, (acc.reason_code, acc.detail)
    assert len(calls) == 1
    assert calls[0]["receipt_id"] == result.handoff["receipt_id"]
    assert calls[0]["grant_authority"] is worker.inference_authority
    assert calls[0]["authorized_operation"] == ADM.GRANT_OPERATION_INFER
    # The inference job id is the deterministic one derived from the receipt.
    assert calls[0]["inference_job_id"] == acc.job.job_id
    # The worker's service reads bytes; no other byte source exists.
    assert "capture_id" not in calls[0]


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
def test_cp03_group_a_missing_inference_authority_rejected(tmp_path):
    """R11: the owner INFERENCE GRANT authority is the required gate.

    The legacy upload admission/authority are optional context: validated
    defensively only when supplied, never consulted for authorization.
    """
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    # No inference grant authority anywhere -> fail closed.
    bare = W.P6InferenceWorker(
        byte_store=bs, receipt_store=rs, job_store=js, clock=worker.clock,
        authority=None, inference_authority=None, predictor=SUP03.FixturePredictor(),
        service=service, enforce_cpu_policy=False,
        execution_mode=W.EXECUTION_MODE_SYNTHETIC, permit_synthetic_fixture=True,
    )
    acc = bare.accept_handoff(result.handoff, admission=admission)
    assert acc.accepted is False and acc.reason_code == "NO_TRUSTED_INFERENCE_AUTHORITY"
    acc2 = worker.accept_handoff(result.handoff, inference_authority="NOT_AN_AUTHORITY")
    assert acc2.accepted is False and acc2.reason_code == "NO_TRUSTED_INFERENCE_AUTHORITY"
    # Missing inference grant inside a valid authority -> refused by code.
    empty = SUP03.inference_authority_with()
    empty_worker = _worker_for(service, bs, rs, js, worker.clock, empty)
    acc3 = empty_worker.accept_handoff(result.handoff)
    assert acc3.accepted is False and acc3.reason_code == "INFERENCE_GRANT_MISSING"
    # A malformed legacy context is still rejected defensively.
    acc4 = worker.accept_handoff(result.handoff, admission=object())
    assert acc4.accepted is False and acc4.reason_code == "NO_TRUSTED_ADMISSION_CONTEXT"
    acc5 = worker.accept_handoff(result.handoff, authority="NOT_AN_AUTHORITY")
    assert acc5.accepted is False and acc5.reason_code == "NO_TRUSTED_AUTHORITY"
    assert js.job_count() == 0


def test_cp03_group_a_revoked_upload_lease_does_not_block_inference_grant(tmp_path):
    """R11: the upload lease is SEPARATE from the inference grant.

    A revoked upload lease after a durable receipt does NOT authorize — and
    does not block — an independent inference grant.
    """
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    authority = SUP03.default_authority()
    authority.revoke_lease("lease-1")
    acc = worker.accept_handoff(result.handoff, admission=admission, authority=authority)
    assert acc.accepted is True, (acc.reason_code, acc.detail)
    assert acc.revalidation["inference_grant"]["upload_authority_consulted"] is False
    # ... but a revoked INFERENCE grant is refused.
    ga = worker.inference_authority
    for grant in list(ga.grants.values()):
        ga.revoke_grant(grant.grant_id)
    acc2 = worker.accept_handoff(result.handoff, admission=admission, authority=authority)
    assert acc2.accepted is False
    assert acc2.reason_code == "INFERENCE_GRANT_REVOKED"


def test_cp03_group_a_expired_capture_still_inferable_under_grant(tmp_path):
    """R11: expiry of the upload capture authorization does not couple to inference."""
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    late_clock = SUP.make_clock("2026-12-14T12:15:00Z")  # capture expired 12:10
    worker.clock = late_clock
    worker.service = SUP03.SVC.P6UploadIngestionService(
        byte_store=bs, receipt_store=rs, clock=late_clock, authority=SUP03.default_authority()
    )
    acc = worker.accept_handoff(result.handoff, admission=admission)
    assert acc.accepted is True, (acc.reason_code, acc.detail)
    assert js.job_count() == 1


def test_cp03_group_a_unknown_receipt_refused(tmp_path):
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    bad = copy.deepcopy(result.handoff)
    bad["receipt_id"] = "rcpt-UNKNOWN"
    acc = worker.accept_handoff(bad, admission=admission)
    assert acc.accepted is False
    assert acc.reason_code == "RECEIPT_NOT_FOUND"
    assert js.job_count() == 0


def test_cp03_group_a_grant_bound_to_other_capture_is_refused(tmp_path):
    """A grant bound to another capture's identity cannot authorize this job."""
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    # Legacy admission for another capture is NOT consulted for inference.
    other = SUP.make_admission(capture_id="cap-OTHER", expected_job_id="job-1")
    acc = worker.accept_handoff(result.handoff, admission=other)
    assert acc.accepted is True, (acc.reason_code, acc.detail)
    # A grant whose capture identity differs from the receipt is refused.
    wrong_capture = SUP03.grant_for_receipt(result.receipt, capture_id="cap-OTHER")
    ga = SUP03.inference_authority_with(wrong_capture)
    wrong_capture_worker = _worker_for(service, bs, rs, js, worker.clock, ga)
    acc2 = wrong_capture_worker.accept_handoff(result.handoff, admission=admission)
    assert acc2.accepted is False
    assert acc2.reason_code == "INFERENCE_GRANT_CAPTURE_MISMATCH"


# --------------------------------------------------------------------------- #
# Field-by-field comparison against the authoritative receipt
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "field,mutated,expected_field",
    [
        ("capture_id", "cap-1-tampered", "capture_id"),
        ("job_id", "job-9", "job_id"),
        ("node_id", "cam-9", "node_id"),
        ("boot_id", "cb9", "boot_id"),
        ("binding_revision", 9, "binding_revision"),
        ("protocol_version", "f01-msg/3.0", "protocol_version"),
        ("image_contract_version", "f01-msg/1.0", "image_contract_version"),
        ("media_type", "image/png", "media_type"),
        ("bytes_sha256", "0" * 64, "bytes_sha256"),
        ("byte_length", 12345, "byte_length"),
        # The handoff's protected_object_key maps to receipt storage_object_key.
        ("protected_object_key", "objects/x/y.jpg", "storage_object_key"),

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


@pytest.mark.parametrize(
    "field,mutated",
    [("lease_id", "lease-9"), ("authority_id", "SOME_OTHER_AUTHORITY")],
)
def test_cp03_group_a_legacy_handoff_metadata_is_not_receipt_identity(tmp_path, field, mutated):
    service, bs, rs, js, root, admission, payload, result, worker = _ingested(tmp_path)
    bad = copy.deepcopy(result.handoff)
    bad[field] = mutated
    acc = worker.accept_handoff(bad, admission=admission)
    assert acc.accepted is True, (field, acc.reason_code, acc.detail)
    assert acc.reason_code == "OK"
    assert acc.job is not None and acc.job.state == W.STATE_PENDING
    assert js.job_count() == 1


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
        authority=SUP03.default_authority(),
        inference_authority=SUP03.default_inference_authority(result.receipt),
        predictor=SUP03.FixturePredictor(),
        enforce_cpu_policy=False, worker_id="worker-other",
        execution_mode=W.EXECUTION_MODE_SYNTHETIC, permit_synthetic_fixture=True,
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
