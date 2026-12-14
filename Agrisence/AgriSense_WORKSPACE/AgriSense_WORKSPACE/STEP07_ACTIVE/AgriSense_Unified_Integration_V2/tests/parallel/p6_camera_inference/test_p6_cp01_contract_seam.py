"""P6 CP01-CORRECTIVE — executable contract seam controls (metadata/correlation only).

Directive 02 corrective note (independent Central P6-R02/R03): the CP01 unit
helpers `validate_image_upload_bytes` and `validate_receipt_against_upload`
were removed from the operational seam. The controls below now target
`synthetic_inspect_upload_bytes` (always SYNTHETIC_BYTE_INSPECTION_ONLY, never
an operational tier) and `validate_in_memory_receipt_record` (always refusal).
The genuinely operational byte/decoder/receipt paths are covered by the CP02
suite (`test_p6_cp02_*`).

RUNTIME CLASS: ORDINARY_DEVELOPMENT_CONTRACT_TEST_ENV (Python 3.11.2 +
pytest 9.2.0 + rfc8785 0.1.4). This is NOT the P1-qualified runtime, and
nothing here is model execution, real JPEG decoding, durable storage, or
integrated-system evidence.

EVIDENCE LABELS
* ``ACTUAL_CONTRACT_EXECUTION`` — the frozen F01 validator
  (``iot/f01_contracts.py``, blob ``33b3d633...``) is imported and executed.
* ``SYNTHETIC_FIXTURE_CONTROL`` — the fixtures under
  ``tests/fixtures/f01_{d2,e2a,e2r1}`` are the accepted synthetic vectors;
  every mutated claim is re-signed with RFC 8785 so the only difference from
  the accepted vector is the field under test.
* No test claims ``ACTUAL_BYTES_VALIDATED`` unless an injected predicate says
  so; the synthetic predicate used here is explicitly labelled inert and is
  never a real JPEG decoder.

CAUSAL CONTROLS
``test_p6_t13_*`` copy the produced seam into a disposable directory, apply
one narrow mutation that removes a single enforcement gate, and prove the
matching negative control then stops being rejected. The mutated copies are
never imported from the repository and are never committed.
"""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest
import rfc8785

BACKEND = Path(__file__).resolve().parents[3]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from iot import f01_contracts as F01  # noqa: E402
from scripts.parallel.p6_camera_inference import p6_contract_seam as S  # noqa: E402

DEPLOYMENT = F01.Deployment("simulation", "lab-sim")
FIXTURE_DIR = BACKEND / "tests" / "fixtures"
POSITIVE = {
    F01.PROTOCOL_VERSION: json.loads((FIXTURE_DIR / "f01_d2" / "positive.json").read_text("utf-8")),
    F01.PROTOCOL_VERSION_V2: json.loads((FIXTURE_DIR / "f01_e2a" / "positive.json").read_text("utf-8")),
    F01.PROTOCOL_VERSION_V3: json.loads((FIXTURE_DIR / "f01_e2r1" / "positive.json").read_text("utf-8")),
}
VERSIONS = (F01.PROTOCOL_VERSION, F01.PROTOCOL_VERSION_V2, F01.PROTOCOL_VERSION_V3)
SEAM_SOURCE = Path(S.__file__)


def wire(message: dict) -> str:
    return json.dumps(message, ensure_ascii=False)


def signed(message: dict) -> str:
    message["sha256"] = hashlib.sha256(rfc8785.dumps(message["content"])).hexdigest()
    return wire(message)


def fixture(version: str, name: str) -> dict:
    return copy.deepcopy(POSITIVE[version][name])


def mutate(version: str, name: str, setter) -> str:
    message = fixture(version, name)
    setter(message)
    return signed(message)


def context_for(**overrides) -> S.TrustedPrincipalContext:
    base = dict(
        deployment=DEPLOYMENT,
        node_id="sim-camera-1",
        boot_id="boot-1",
        binding_revision=3,
        session_id="session-1",
        authority_source="TEST_SYNTHETIC_OWNER_CONTEXT",
        capture_id="sim-cap-1",
        expires_at=None,
    )
    base.update(overrides)
    return S.TrustedPrincipalContext(**base)


def upload_with_payload(version: str, payload: bytes):
    """SYNTHETIC image_upload whose metadata honestly describes `payload`."""
    message = fixture(version, "image_upload")
    message["content"]["body"]["byte_length"] = len(payload)
    message["content"]["body"]["bytes_sha256"] = hashlib.sha256(payload).hexdigest()
    return S.validate_image_upload_against_context(
        signed(message), context=context_for(), expected_protocol_version=version
    )


# --------------------------------------------------------------------------- #
# T01 — positive controls: valid capture request / upload metadata / shapes
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("version", VERSIONS)
def test_p6_t01_valid_capture_request_accepted_at_schema_tier(version):
    raw = signed(fixture(version, "capture_request"))
    outcome = S.validate_envelope(
        raw, expected_deployment=DEPLOYMENT, expected_protocol_version=version
    )
    assert outcome.status is S.OutcomeStatus.ACCEPTED
    assert outcome.tier is S.EvidenceTier.SCHEMA_AND_METADATA_VALID
    assert isinstance(outcome.message.body, F01.CaptureRequest)
    assert outcome.message.body.capture_id == "sim-cap-1"


@pytest.mark.parametrize("version", VERSIONS)
def test_p6_t01_valid_image_upload_metadata_accepted_at_schema_tier(version):
    raw = signed(fixture(version, "image_upload"))
    outcome = S.validate_envelope(
        raw, expected_deployment=DEPLOYMENT, expected_protocol_version=version
    )
    assert outcome.status is S.OutcomeStatus.ACCEPTED
    assert outcome.tier is S.EvidenceTier.SCHEMA_AND_METADATA_VALID
    body = outcome.message.body
    assert isinstance(body, F01.ImageUpload)
    assert body.media_type == "image/jpeg"
    assert body.byte_length == 30


@pytest.mark.parametrize("version", VERSIONS)
def test_p6_t01_upload_and_receipt_metadata_correlate_at_claim_tier(version):
    upload = S.validate_image_upload_against_context(
        signed(fixture(version, "image_upload")),
        context=context_for(),
        expected_protocol_version=version,
    )
    receipt = S.validate_image_receipt_against_context(
        signed(fixture(version, "image_receipt")),
        context=context_for(),
        expected_protocol_version=version,
    )
    assert upload.status is S.OutcomeStatus.ACCEPTED
    assert upload.tier is S.EvidenceTier.AUTHENTICATED_DEVICE_AND_SCOPED_CLAIM
    assert receipt.status is S.OutcomeStatus.ACCEPTED
    correlated = S.correlate_image_upload_and_receipt(upload, receipt)
    assert correlated.status is S.OutcomeStatus.ACCEPTED
    # Correlation cannot exceed the weaker input tier and never becomes durable.
    assert correlated.tier is S.EvidenceTier.AUTHENTICATED_DEVICE_AND_SCOPED_CLAIM


@pytest.mark.parametrize("version", VERSIONS)
def test_p6_t01_capture_request_status_and_upload_correlate(version):
    request = S.validate_capture_request_against_context(
        signed(fixture(version, "capture_request")),
        context=context_for(),
        expected_protocol_version=version,
    )
    assert request.status is S.OutcomeStatus.ACCEPTED
    status = S.validate_capture_status_against_context(
        signed(fixture(version, "capture_status")),
        context=context_for(),
        expected_protocol_version=version,
    )
    upload = S.validate_image_upload_against_context(
        signed(fixture(version, "image_upload")),
        context=context_for(),
        expected_protocol_version=version,
    )
    assert S.correlate_capture_and_status(request, status).status is S.OutcomeStatus.ACCEPTED
    assert S.correlate_capture_and_upload(request, upload).status is S.OutcomeStatus.ACCEPTED


@pytest.mark.parametrize("version", VERSIONS)
def test_p6_t01_strict_json_and_duplicate_keys_rejected(version):
    raw = signed(fixture(version, "image_upload"))
    # Duplicate JSON object key must be rejected before JCS.
    tampered = raw.replace('"session_id": "session-1"', '"session_id": "session-1", "session_id": "session-1"', 1)
    outcome = S.validate_envelope(
        tampered, expected_deployment=DEPLOYMENT, expected_protocol_version=version
    )
    assert outcome.status is S.OutcomeStatus.REJECTED
    assert outcome.reason_code == "CONTRACT_REJECTED"


# --------------------------------------------------------------------------- #
# T02 — wrong scope/device/crop/job/version claims
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "field,value,code",
    [
        ("node_id", "other-node", "NODE_MISMATCH"),
        ("boot_id", "other-boot", "BOOT_MISMATCH"),
        ("binding_revision", 4, "BINDING_MISMATCH"),
    ],
)
def test_p6_t02_device_claim_mismatch_rejected(field, value, code):
    version = F01.PROTOCOL_VERSION_V2
    raw = mutate(version, "image_upload", lambda m: m["content"].__setitem__(field, value))
    outcome = S.validate_image_upload_against_context(
        raw, context=context_for(), expected_protocol_version=version
    )
    assert outcome.status is S.OutcomeStatus.REJECTED
    assert outcome.reason_code == code


def test_p6_t02_session_claim_mismatch_rejected():
    version = F01.PROTOCOL_VERSION_V2
    raw = signed(fixture(version, "image_upload"))
    outcome = S.validate_image_upload_against_context(
        raw,
        context=context_for(session_id="other-session"),
        expected_protocol_version=version,
    )
    assert outcome.status is S.OutcomeStatus.REJECTED
    assert outcome.reason_code == "SESSION_MISMATCH"


def test_p6_t02_capture_id_mismatch_between_request_and_context_rejected():
    version = F01.PROTOCOL_VERSION_V2
    raw = signed(fixture(version, "capture_request"))
    outcome = S.validate_capture_request_against_context(
        raw,
        context=context_for(capture_id="other-capture"),
        expected_protocol_version=version,
    )
    assert outcome.status is S.OutcomeStatus.REJECTED
    assert outcome.reason_code == "CAPTURE_MISMATCH"


def test_p6_t02_wrong_capture_identity_correlation_rejected():
    version = F01.PROTOCOL_VERSION_V2
    request = S.validate_envelope(
        signed(fixture(version, "capture_request")),
        expected_deployment=DEPLOYMENT,
        expected_protocol_version=version,
    )
    other = S.validate_envelope(
        mutate(
            version,
            "capture_status",
            lambda m: m["content"]["body"].__setitem__("capture_id", "other-cap"),
        ),
        expected_deployment=DEPLOYMENT,
        expected_protocol_version=version,
    )
    assert other.status is S.OutcomeStatus.ACCEPTED  # still schema-valid
    correlated = S.correlate_capture_and_status(request, other)
    assert correlated.status is S.OutcomeStatus.REJECTED
    assert correlated.reason_code == "CAPTURE_CORRELATION_REJECTED"


def test_p6_t02_wrong_kind_in_context_slot_rejected():
    version = F01.PROTOCOL_VERSION_V2
    outcome = S.validate_image_upload_against_context(
        signed(fixture(version, "capture_status")),
        context=context_for(),
        expected_protocol_version=version,
    )
    assert outcome.status is S.OutcomeStatus.REJECTED
    assert outcome.reason_code == "WRONG_KIND"


# --------------------------------------------------------------------------- #
# T03 — exact size boundary and over-limit rejection (version semantics)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("version", (F01.PROTOCOL_VERSION_V2, F01.PROTOCOL_VERSION_V3))
def test_p6_t03_exact_15728640_byte_boundary_accepted(version):
    raw = mutate(
        version,
        "image_upload",
        lambda m: m["content"]["body"].__setitem__("byte_length", F01.MAX_IMAGE_BYTES_V2),
    )
    outcome = S.validate_envelope(
        raw, expected_deployment=DEPLOYMENT, expected_protocol_version=version
    )
    assert outcome.status is S.OutcomeStatus.ACCEPTED
    assert outcome.message.body.byte_length == 15728640
    assert F01.MAX_IMAGE_BYTES_V2 == 15 * 1024 * 1024 == 15728640


@pytest.mark.parametrize("version", (F01.PROTOCOL_VERSION_V2, F01.PROTOCOL_VERSION_V3))
def test_p6_t03_over_limit_15728641_rejected(version):
    raw = mutate(
        version,
        "image_upload",
        lambda m: m["content"]["body"].__setitem__("byte_length", F01.MAX_IMAGE_BYTES_V2 + 1),
    )
    outcome = S.validate_envelope(
        raw, expected_deployment=DEPLOYMENT, expected_protocol_version=version
    )
    assert outcome.status is S.OutcomeStatus.REJECTED
    assert outcome.reason_code == "CONTRACT_REJECTED"


def test_p6_t03_v1_does_not_apply_the_v2_limit_boundary_is_version_specific():
    """The 15 MiB cap is a v2/v3 rule; v1 accepts the same value.

    This is boundary semantics verified from the frozen source, not an assumption.
    """
    raw = mutate(
        F01.PROTOCOL_VERSION,
        "image_upload",
        lambda m: m["content"]["body"].__setitem__("byte_length", F01.MAX_IMAGE_BYTES_V2 + 1),
    )
    outcome = S.validate_envelope(
        raw,
        expected_deployment=DEPLOYMENT,
        expected_protocol_version=F01.PROTOCOL_VERSION,
    )
    assert outcome.status is S.OutcomeStatus.ACCEPTED
    assert outcome.message.body.byte_length == 15728641


def test_p6_t03_zero_length_image_rejected():
    version = F01.PROTOCOL_VERSION_V2
    raw = mutate(
        version, "image_upload", lambda m: m["content"]["body"].__setitem__("byte_length", 0)
    )
    outcome = S.validate_envelope(
        raw, expected_deployment=DEPLOYMENT, expected_protocol_version=version
    )
    assert outcome.status is S.OutcomeStatus.REJECTED


def test_p6_t03_bool_byte_length_is_not_an_integer():
    version = F01.PROTOCOL_VERSION_V2
    raw = mutate(
        version, "image_upload", lambda m: m["content"]["body"].__setitem__("byte_length", True)
    )
    outcome = S.validate_envelope(
        raw, expected_deployment=DEPLOYMENT, expected_protocol_version=version
    )
    assert outcome.status is S.OutcomeStatus.REJECTED


# --------------------------------------------------------------------------- #
# T04 — MIME, digest, malformed metadata rejections
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("media", ["image/png", "image/jpg", "application/octet-stream", ""])
def test_p6_t04_invalid_media_type_rejected(media):
    version = F01.PROTOCOL_VERSION_V2
    raw = mutate(
        version, "image_upload", lambda m: m["content"]["body"].__setitem__("media_type", media)
    )
    outcome = S.validate_envelope(
        raw, expected_deployment=DEPLOYMENT, expected_protocol_version=version
    )
    assert outcome.status is S.OutcomeStatus.REJECTED


@pytest.mark.parametrize("digest", ["F" * 64, "0" * 63, "g" * 64])
def test_p6_t04_invalid_digest_rejected(digest):
    version = F01.PROTOCOL_VERSION_V2
    raw = mutate(
        version, "image_upload", lambda m: m["content"]["body"].__setitem__("bytes_sha256", digest)
    )
    outcome = S.validate_envelope(
        raw, expected_deployment=DEPLOYMENT, expected_protocol_version=version
    )
    assert outcome.status is S.OutcomeStatus.REJECTED


def test_p6_t04_content_digest_mismatch_rejected_even_with_valid_body():
    version = F01.PROTOCOL_VERSION_V2
    message = fixture(version, "image_upload")
    # Corrupt the envelope digest without re-signing the content.
    message["sha256"] = "0" * 64
    outcome = S.validate_envelope(
        wire(message), expected_deployment=DEPLOYMENT, expected_protocol_version=version
    )
    assert outcome.status is S.OutcomeStatus.REJECTED
    assert "digest mismatch" in outcome.detail


@pytest.mark.parametrize(
    "field,value",
    [("capture_id", "other-capture"), ("byte_length", 31), ("bytes_sha256", "0" * 64)],
)
def test_p6_t04_inconsistent_receipt_metadata_rejected(field, value):
    version = F01.PROTOCOL_VERSION_V2
    upload = S.validate_image_upload_against_context(
        signed(fixture(version, "image_upload")),
        context=context_for(),
        expected_protocol_version=version,
    )
    receipt_raw = mutate(
        version, "image_receipt", lambda m: m["content"]["body"].__setitem__(field, value)
    )
    # Schema tier only here: the point of this control is that the receipt is
    # structurally valid by itself and only *correlation* detects the conflict.
    receipt = S.validate_envelope(
        receipt_raw, expected_deployment=DEPLOYMENT, expected_protocol_version=version
    )
    assert receipt.status is S.OutcomeStatus.ACCEPTED, (
        "the receipt is still schema-valid on its own; only correlation detects the conflict"
    )
    correlated = S.correlate_image_upload_and_receipt(upload, receipt)
    assert correlated.status is S.OutcomeStatus.REJECTED
    assert correlated.reason_code == "IMAGE_CORRELATION_REJECTED"


@pytest.mark.parametrize(
    "path,value,code",
    [
        (("content", "body", "capture_id"), "other-capture", "CAPTURE_MISMATCH"),
        (("content", "node_id"), "other-node", "NODE_MISMATCH"),
        (("content", "boot_id"), "other-boot", "BOOT_MISMATCH"),
    ],
)
def test_p6_t04_context_gate_catches_receipt_field_conflicts_earlier(path, value, code):
    """Separate gate: the trusted context rejects receipt conflicts before correlation."""
    version = F01.PROTOCOL_VERSION_V2
    raw = mutate(version, "image_receipt", lambda m: _set_path(m, path, value))
    outcome = S.validate_image_receipt_against_context(
        raw, context=context_for(), expected_protocol_version=version
    )
    assert outcome.status is S.OutcomeStatus.REJECTED
    assert outcome.reason_code == code


def test_p6_t04_context_gate_catches_receipt_session_conflict():
    version = F01.PROTOCOL_VERSION_V2
    raw = signed(fixture(version, "image_receipt"))
    outcome = S.validate_image_receipt_against_context(
        raw,
        context=context_for(session_id="other-session"),
        expected_protocol_version=version,
    )
    assert outcome.status is S.OutcomeStatus.REJECTED
    assert outcome.reason_code == "SESSION_MISMATCH"


def _set_path(message: dict, path: tuple, value) -> None:
    node = message
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value


def test_p6_t04_receipt_status_vocabulary_is_closed():
    version = F01.PROTOCOL_VERSION_V2
    raw = mutate(
        version, "image_receipt", lambda m: m["content"]["body"].__setitem__("status", "stored")
    )
    outcome = S.validate_envelope(
        raw, expected_deployment=DEPLOYMENT, expected_protocol_version=version
    )
    assert outcome.status is S.OutcomeStatus.REJECTED


# --------------------------------------------------------------------------- #
# Unsupported version/profile rejection
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("bogus", ["f01-msg/9.9", "f01-msg/2.1", "", "F01-MSG/2.0"])
def test_p6_unsupported_selected_version_rejected(bogus):
    outcome = S.validate_envelope(
        signed(fixture(F01.PROTOCOL_VERSION_V2, "image_upload")),
        expected_deployment=DEPLOYMENT,
        expected_protocol_version=bogus,
    )
    assert outcome.status is S.OutcomeStatus.REJECTED
    assert outcome.reason_code == "UNSUPPORTED_SELECTED_PROTOCOL"


def test_p6_cross_version_selection_rejected():
    outcome = S.validate_envelope(
        signed(fixture(F01.PROTOCOL_VERSION_V2, "image_upload")),
        expected_deployment=DEPLOYMENT,
        expected_protocol_version=F01.PROTOCOL_VERSION_V3,
    )
    assert outcome.status is S.OutcomeStatus.REJECTED
    assert outcome.reason_code == "CONTRACT_REJECTED"


def test_p6_wrong_expected_deployment_rejected():
    outcome = S.validate_envelope(
        signed(fixture(F01.PROTOCOL_VERSION_V2, "image_upload")),
        expected_deployment=F01.Deployment("physical", "broker"),
        expected_protocol_version=F01.PROTOCOL_VERSION_V2,
    )
    assert outcome.status is S.OutcomeStatus.REJECTED
    assert "deployment mismatch" in outcome.detail


# --------------------------------------------------------------------------- #
# Tier distinction — metadata is not receipt, receipt is not inference
# --------------------------------------------------------------------------- #
def test_p6_metadata_validation_never_reaches_receipt_or_inference_tiers():
    version = F01.PROTOCOL_VERSION_V2
    upload = S.validate_image_upload_against_context(
        signed(fixture(version, "image_upload")),
        context=context_for(),
        expected_protocol_version=version,
    )
    assert upload.tier is S.EvidenceTier.AUTHENTICATED_DEVICE_AND_SCOPED_CLAIM
    receipt = S.validate_image_receipt_against_context(
        signed(fixture(version, "image_receipt")),
        context=context_for(),
        expected_protocol_version=version,
    )
    correlated = S.correlate_image_upload_and_receipt(upload, receipt)
    assert correlated.tier is not S.EvidenceTier.DURABLE_UPLOAD_RECEIPT
    assert correlated.tier is not S.EvidenceTier.INFERENCE_JOB_COMPLETION


def test_p6_inference_completion_is_explicitly_unavailable_in_cp01():
    outcome = S.inference_completion_is_not_established()
    assert outcome.status is S.OutcomeStatus.REJECTED
    assert outcome.reason_code == "NOT_IMPLEMENTED_IN_CP02"


# --------------------------------------------------------------------------- #
# Synthetic byte predicate controls (seam causality, NOT real JPEG decode)
# --------------------------------------------------------------------------- #
class _InertPredicate:
    """SYNTHETIC predicate that only checks length/digest; no real decode."""

    def __init__(self, *, actual_decode_observed: bool):
        self.actual_decode_observed = actual_decode_observed
        self.calls = 0

    def __call__(self, raw: bytes, *, expected_length: int, expected_sha256: str):
        self.calls += 1
        if len(raw) != expected_length:
            return S.ByteInspection(False, "LENGTH_MISMATCH", "synthetic")
        if hashlib.sha256(raw).hexdigest() != expected_sha256:
            return S.ByteInspection(False, "DIGEST_MISMATCH", "synthetic")
        return S.ByteInspection(
            True,
            "OK",
            "synthetic inert test predicate",
            actual_decode_observed=self.actual_decode_observed,
        )


def test_p6_synthetic_predicate_without_actual_decode_is_synthetic_only():
    """A metadata-only predicate can NEVER reach an operational tier."""
    version = F01.PROTOCOL_VERSION_V2
    payload = b"SYNTHETIC-NOT-A-JPEG-" + b"\x00" * 10
    upload = upload_with_payload(version, payload)
    assert upload.status is S.OutcomeStatus.ACCEPTED
    predicate = _InertPredicate(actual_decode_observed=False)
    outcome = S.synthetic_inspect_upload_bytes(upload, payload, predicate)
    assert outcome.status is S.OutcomeStatus.ACCEPTED
    assert outcome.tier is S.EvidenceTier.SYNTHETIC_BYTE_INSPECTION_ONLY
    assert outcome.tier is not S.EvidenceTier.ACTUAL_BYTES_VALIDATED
    assert predicate.calls == 1


def test_p6_synthetic_predicate_claiming_decode_stays_synthetic_only():
    """P6-R02: a predicate asserting actual_decode_observed=True is NOT operational proof."""
    version = F01.PROTOCOL_VERSION_V2
    payload = b"SYNTHETIC-BYTES-2" * 2
    upload = upload_with_payload(version, payload)
    outcome = S.synthetic_inspect_upload_bytes(
        upload, payload, _InertPredicate(actual_decode_observed=True)
    )
    assert outcome.status is S.OutcomeStatus.ACCEPTED
    assert outcome.tier is S.EvidenceTier.SYNTHETIC_BYTE_INSPECTION_ONLY
    assert outcome.tier is not S.EvidenceTier.ACTUAL_BYTES_VALIDATED
    assert outcome.reason_code == "SYNTHETIC_ACCEPTED_NOT_OPERATIONAL"


def test_p6_byte_validation_length_and_digest_gates():
    version = F01.PROTOCOL_VERSION_V2
    payload = b"SYNTHETIC-BYTES-1" * 2
    upload = upload_with_payload(version, payload)
    outcome = S.synthetic_inspect_upload_bytes(
        upload, payload + b"x", _InertPredicate(actual_decode_observed=True)
    )
    assert outcome.status is S.OutcomeStatus.REJECTED
    assert outcome.reason_code == "LENGTH_MISMATCH"
    other = b"A" * len(payload)
    outcome = S.synthetic_inspect_upload_bytes(
        upload, other, _InertPredicate(actual_decode_observed=True)
    )
    assert outcome.status is S.OutcomeStatus.REJECTED
    assert outcome.reason_code == "DIGEST_MISMATCH"


def test_p6_in_memory_receipt_record_is_never_durability_evidence():
    """P6-R03: a caller-constructed in-memory record never establishes durability."""
    version = F01.PROTOCOL_VERSION_V2
    payload = b"SYNTHETIC-BYTES-3" * 2
    record = S.DurableReceiptRecord(
        receipt_id="sim-receipt-1",
        capture_id="sim-cap-1",
        media_type="image/jpeg",
        byte_length=len(payload),
        bytes_sha256=hashlib.sha256(payload).hexdigest(),
    )
    outcome = S.validate_in_memory_receipt_record(record)
    assert outcome.status is S.OutcomeStatus.REJECTED
    assert outcome.reason_code == "IN_MEMORY_RECORD_NOT_DURABLE"
    assert outcome.tier is None


def test_p6_in_memory_receipt_record_status_and_missing_are_distinguished():
    non_durable = S.DurableReceiptRecord(
        receipt_id="r", capture_id="c", media_type="image/jpeg",
        byte_length=1, bytes_sha256="0" * 64, status="reserved",
    )
    out = S.validate_in_memory_receipt_record(non_durable)
    assert out.status is S.OutcomeStatus.REJECTED
    assert out.reason_code == "RECORD_STATUS_NOT_DURABLE"
    missing = S.validate_in_memory_receipt_record(None)
    assert missing.status is S.OutcomeStatus.REJECTED
    assert missing.reason_code == "NO_RECORD"


# --------------------------------------------------------------------------- #
# T13 — causal controls on a disposable mutated copy of the seam
# --------------------------------------------------------------------------- #
def _load_mutated(source_text: str, name: str, tmp_path: Path):
    path = tmp_path / f"{name}.py"
    path.write_text(source_text, encoding="utf-8")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _mutant_context(module):
    return module.TrustedPrincipalContext(
        deployment=DEPLOYMENT,
        node_id="sim-camera-1",
        boot_id="boot-1",
        binding_revision=3,
        session_id="session-1",
        capture_id="sim-cap-1",
    )


def test_p6_t13_bypassing_synthetic_tier_boundary_is_caught(tmp_path):
    """Correction of the CP01 decode mutation: the genuine seam can no longer emit
    ACTUAL_BYTES_VALIDATED from a predicate. The mutant that restores that
    emission is caught by the operational-tier assertion."""
    mutation = """    return _accept(
        EvidenceTier.SYNTHETIC_BYTE_INSPECTION_ONLY,"""
    source = SEAM_SOURCE.read_text(encoding="utf-8")
    assert source.count(mutation) == 1, "synthetic-tier return anchor must be unique"
    mutant = _load_mutated(
        source.replace(
            mutation,
            """    return _accept(
        EvidenceTier.ACTUAL_BYTES_VALIDATED,  # MUTATION: restore CP01 escalation""",
        ),
        "p6_cp01_mutant_synthetic_tier",
        tmp_path,
    )
    version = F01.PROTOCOL_VERSION_V2
    payload = b"CAUSAL-SYNTHETIC-PAYLOAD"
    message = fixture(version, "image_upload")
    message["content"]["body"]["byte_length"] = len(payload)
    message["content"]["body"]["bytes_sha256"] = hashlib.sha256(payload).hexdigest()
    raw = signed(message)

    genuine_upload = S.validate_image_upload_against_context(
        raw, context=context_for(), expected_protocol_version=version
    )
    genuine = S.synthetic_inspect_upload_bytes(
        genuine_upload, payload, _InertPredicate(actual_decode_observed=True)
    )
    assert genuine.tier is S.EvidenceTier.SYNTHETIC_BYTE_INSPECTION_ONLY
    assert genuine.tier is not S.EvidenceTier.ACTUAL_BYTES_VALIDATED

    mutant_upload = mutant.validate_image_upload_against_context(
        raw, context=_mutant_context(mutant), expected_protocol_version=version
    )

    def mutant_predicate(raw_bytes, *, expected_length, expected_sha256):
        return mutant.ByteInspection(True, "OK", "mutant", actual_decode_observed=True)

    mutant_outcome = mutant.synthetic_inspect_upload_bytes(
        mutant_upload, payload, mutant_predicate
    )
    assert mutant_outcome.status is mutant.OutcomeStatus.ACCEPTED
    assert mutant_outcome.tier is mutant.EvidenceTier.ACTUAL_BYTES_VALIDATED, (
        "the mutated seam must reproduce the CP01 escalation defect"
    )


def test_p6_t13_bypassing_node_context_gate_is_caught(tmp_path):
    mutation = "if message.node_id != context.node_id:"
    source = SEAM_SOURCE.read_text(encoding="utf-8")
    assert source.count(mutation) == 1
    mutant = _load_mutated(
        source.replace(mutation, "if False:  # MUTATION: bypass node-context gate"),
        "p6_cp01_mutant_node",
        tmp_path,
    )
    version = F01.PROTOCOL_VERSION_V2
    bad_raw = mutate(
        version, "image_upload", lambda m: m["content"].__setitem__("node_id", "other-node")
    )
    genuine = S.validate_image_upload_against_context(
        bad_raw, context=context_for(), expected_protocol_version=version
    )
    assert genuine.status is S.OutcomeStatus.REJECTED
    assert genuine.reason_code == "NODE_MISMATCH"

    mutant_outcome = mutant.validate_image_upload_against_context(
        bad_raw, context=_mutant_context(mutant), expected_protocol_version=version
    )
    assert mutant_outcome.status is mutant.OutcomeStatus.ACCEPTED, (
        "the mutated seam accepted a node_id-mismatched claim"
    )


def test_p6_t13_bypassing_exact_length_gate_is_caught(tmp_path):
    mutation = "if len(raw_bytes) != body.byte_length:"
    source = SEAM_SOURCE.read_text(encoding="utf-8")
    assert source.count(mutation) == 1
    mutant = _load_mutated(
        source.replace(mutation, "if False:  # MUTATION: bypass exact-length gate"),
        "p6_cp01_mutant_length",
        tmp_path,
    )
    version = F01.PROTOCOL_VERSION_V2
    payload = b"CAUSAL-LENGTH-PAYLOAD"
    message = fixture(version, "image_upload")
    message["content"]["body"]["byte_length"] = len(payload)
    message["content"]["body"]["bytes_sha256"] = hashlib.sha256(payload).hexdigest()
    raw = signed(message)
    genuine_upload = S.validate_image_upload_against_context(
        raw, context=context_for(), expected_protocol_version=version
    )
    genuine = S.synthetic_inspect_upload_bytes(
        genuine_upload, payload + b"EXTRA", _InertPredicate(actual_decode_observed=True)
    )
    assert genuine.status is S.OutcomeStatus.REJECTED
    assert genuine.reason_code == "LENGTH_MISMATCH"

    mutant_upload = mutant.validate_image_upload_against_context(
        raw, context=_mutant_context(mutant), expected_protocol_version=version
    )

    def mutant_predicate(raw_bytes, *, expected_length, expected_sha256):
        return mutant.ByteInspection(True, "OK", "mutant", actual_decode_observed=True)

    mutant_outcome = mutant.synthetic_inspect_upload_bytes(
        mutant_upload, payload + b"EXTRA", mutant_predicate
    )
    # Removing the length gate moves enforcement to the digest gate: still fails closed.
    assert mutant_outcome.status is mutant.OutcomeStatus.REJECTED
    assert mutant_outcome.reason_code == "DIGEST_MISMATCH"


def test_p6_genuine_seam_still_enforces_all_gates():
    """Companion to the mutation tests: the genuine module rejects every negative."""
    version = F01.PROTOCOL_VERSION_V2
    payload = b"GENUINE-CONTROL"
    message = fixture(version, "image_upload")
    message["content"]["body"]["byte_length"] = len(payload)
    message["content"]["body"]["bytes_sha256"] = hashlib.sha256(payload).hexdigest()
    upload = S.validate_image_upload_against_context(
        signed(message), context=context_for(), expected_protocol_version=version
    )
    # The synthetic helper can never produce an operational tier.
    synthetic = S.synthetic_inspect_upload_bytes(
        upload, payload, _InertPredicate(actual_decode_observed=True)
    )
    assert synthetic.tier is S.EvidenceTier.SYNTHETIC_BYTE_INSPECTION_ONLY
    bad_raw = mutate(
        version, "image_upload", lambda m: m["content"].__setitem__("node_id", "other-node")
    )
    assert (
        S.validate_image_upload_against_context(
            bad_raw, context=context_for(), expected_protocol_version=version
        ).reason_code
        == "NODE_MISMATCH"
    )
    assert (
        S.synthetic_inspect_upload_bytes(
            upload, payload + b"X", _InertPredicate(actual_decode_observed=True)
        ).reason_code
        == "LENGTH_MISMATCH"
    )
