"""P6 CP02 GROUP B — trusted capture admission and authority rejection.

Evidence tier: ACTUAL_ISOLATED_IMPLEMENTATION. The admission context is a
labelled FIXTURE authority (P6_FIXTURE_CAPTURE_AUTHORITY_NOT_DEPLOYED_G01_G02);
it is not deployed G01/G02/P5 authority.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import p6_cp02_support as SUP  # noqa: E402

ADM = SUP.ADM
F01 = SUP.F01


@pytest.fixture(scope="module")
def valid_jpeg() -> bytes:
    return SUP.generate_valid_jpeg()


def _ingest(service, raw, *, admission, version=None):
    version = version or (admission.protocol_version if admission else F01.PROTOCOL_VERSION_V2)
    env = SUP.make_upload_envelope(raw, version=version)
    # Align envelope metadata to admission context when present so only the
    # targeted mutation causes rejection.
    if admission is not None:
        env = SUP.make_upload_envelope(
            raw, version=version,
            capture_id=admission.capture_id,
            node_id=admission.context.node_id,
            boot_id=admission.context.boot_id,
            session_id=admission.context.session_id,
            binding_revision=admission.context.binding_revision,
        )
    return service.ingest(env, raw, admission=admission)


def test_group_b_missing_admission_context_fails_closed(tmp_path, valid_jpeg):
    service, *_ = SUP.make_service(tmp_path)
    env = SUP.make_upload_envelope(valid_jpeg, version=F01.PROTOCOL_VERSION_V2)
    result = service.ingest(env, valid_jpeg, admission=None)
    assert result.accepted is False
    assert result.reason_code == "NO_TRUSTED_ADMISSION_CONTEXT"
    assert result.receipt is None


def test_group_b_unset_authority_source_fails_closed(tmp_path, valid_jpeg):
    service, *_ = SUP.make_service(tmp_path)
    admission = SUP.make_admission()
    object.__setattr__(admission.context, "authority_source", "UNSET")
    result = _ingest(service, valid_jpeg, admission=admission)
    assert result.accepted is False
    assert result.reason_code == "MISSING_AUTHORITY_SOURCE"


def test_group_b_fixture_authority_label_present():
    admission = SUP.make_admission()
    assert admission.context.authority_source == ADM.FIXTURE_CAPTURE_AUTHORITY_SOURCE
    assert "FIXTURE" in ADM.FIXTURE_CAPTURE_AUTHORITY_SOURCE
    assert "NOT_DEPLOYED" in ADM.FIXTURE_CAPTURE_AUTHORITY_SOURCE


def test_group_b_revoked_and_inactive_lease_rejected(tmp_path, valid_jpeg):
    service, *_ = SUP.make_service(tmp_path)
    for kwargs, code in (
        ({"lease_revoked": True}, "AUTHORIZATION_REVOKED"),
        ({"lease_active": False}, "LEASE_NOT_ACTIVE"),
    ):
        admission = SUP.make_admission(**kwargs)
        result = _ingest(service, valid_jpeg, admission=admission)
        assert result.accepted is False
        assert result.reason_code == code


def test_group_b_expired_capture_auth_lease_and_context_rejected(tmp_path, valid_jpeg):
    service, *_ = SUP.make_service(tmp_path)
    cases = (
        ({"capture_expires_at": "2026-12-14T11:59:59Z"}, "CAPTURE_EXPIRED"),
        ({"authorization_expires_at": "2026-12-14T11:59:59Z"}, "AUTHORIZATION_EXPIRED"),
        ({"lease_expires_at": "2026-12-14T11:59:59Z"}, "LEASE_EXPIRED"),
        ({"context_expires_at": "2026-12-14T11:59:59Z"}, "CONTEXT_EXPIRED"),
    )
    for kwargs, code in cases:
        admission = SUP.make_admission(**kwargs)
        result = _ingest(service, valid_jpeg, admission=admission)
        assert result.accepted is False
        assert result.reason_code == code, (kwargs, result.reason_code)


def test_group_b_job_mismatch_between_expected_and_lease_rejected(tmp_path, valid_jpeg):
    service, *_ = SUP.make_service(tmp_path)
    admission = SUP.make_admission(expected_job_id="other-job")
    result = _ingest(service, valid_jpeg, admission=admission)
    assert result.accepted is False
    assert result.reason_code == "JOB_MISMATCH"


def test_group_b_unsupported_versions_rejected(tmp_path, valid_jpeg):
    service, *_ = SUP.make_service(tmp_path)
    admission = SUP.make_admission()
    object.__setattr__(admission, "protocol_version", "f01-msg/9.9")
    result = _ingest(service, valid_jpeg, admission=admission, version=F01.PROTOCOL_VERSION_V2)
    assert result.accepted is False
    assert result.reason_code == "UNSUPPORTED_SELECTED_PROTOCOL"
    admission2 = SUP.make_admission()
    object.__setattr__(admission2, "image_contract_version", "image-contract/9.9")
    result2 = _ingest(service, valid_jpeg, admission=admission2)
    assert result2.accepted is False
    assert result2.reason_code == "UNSUPPORTED_IMAGE_CONTRACT_VERSION"


def test_group_b_device_binding_session_and_capture_claims_must_match_context(tmp_path, valid_jpeg):
    service, *_ = SUP.make_service(tmp_path)
    admission = SUP.make_admission()
    # Each env field differs from the trusted context: mismatch codes.
    for field, value, code in (
        ("node_id", "other-node", "NODE_MISMATCH"),
        ("boot_id", "other-boot", "BOOT_MISMATCH"),
        ("binding_revision", 99, "BINDING_MISMATCH"),
        ("session_id", "other-session", "SESSION_MISMATCH"),
    ):
        env = SUP.make_upload_envelope(valid_jpeg, version=F01.PROTOCOL_VERSION_V2)
        import json as _json

        doc = _json.loads(env)
        if field == "session_id":
            doc["session_id"] = value
        else:
            doc["content"][field] = value
        import hashlib as _hashlib
        import rfc8785 as _rfc

        doc["sha256"] = _hashlib.sha256(_rfc.dumps(doc["content"])).hexdigest()
        result = service.ingest(_json.dumps(doc), valid_jpeg, admission=admission)
        assert result.accepted is False, field
        assert result.reason_code == code, (field, result.reason_code)


def test_group_b_capture_id_claim_mismatch_rejected(tmp_path, valid_jpeg):
    service, *_ = SUP.make_service(tmp_path)
    admission = SUP.make_admission(capture_id="cap-1")
    env = SUP.make_upload_envelope(valid_jpeg, version=F01.PROTOCOL_VERSION_V2, capture_id="cap-EVIL")
    result = service.ingest(env, valid_jpeg, admission=admission)
    assert result.accepted is False
    assert result.reason_code == "CAPTURE_MISMATCH"


def test_group_b_wrong_tenant_farm_plot_or_crop_cannot_read_or_store(tmp_path, valid_jpeg):
    """Cross-scope: a receipt committed under scope A is not readable/overwritable by scope B."""
    service, byte_store, receipts, _root = SUP.make_service(tmp_path)
    scope_a = SUP.make_scope(tenant_id="tenant-a", farm_id="farm-1", plot_id="plot-1", crop="cucumber")
    scope_b = SUP.make_scope(tenant_id="tenant-b", farm_id="farm-1", plot_id="plot-1", crop="cucumber")
    scope_c = SUP.make_scope(tenant_id="tenant-a", farm_id="farm-1", plot_id="plot-1", crop="tomato")
    stored = byte_store.put_bytes(scope_a, valid_jpeg)
    # Same digest under scope B is a distinct key; A's bytes are not exposed.
    assert stored.object_key.startswith("objects/tenant-a/farm-1/plot-1/cucumber/")
    with pytest.raises(SUP.STORE.StorageError) as exc:
        byte_store.get_bytes(scope_b, stored.sha256)
    assert exc.value.code == "MISSING_OBJECT"
    assert byte_store.get_bytes(scope_a, stored.sha256) == valid_jpeg
    # crop change is a distinct scope
    assert byte_store.object_key_for(scope_c, stored.sha256) != stored.object_key


def test_group_b_unknown_crop_rejected_at_scope_construction():
    with pytest.raises(ADM.AdmissionRefused):
        ADM.ResourceScope(tenant_id="t", farm_id="f", plot_id="p", crop="banana")


def test_group_b_noncanonical_scope_component_rejected():
    with pytest.raises(ADM.AdmissionRefused):
        ADM.ResourceScope(tenant_id=" Tenant-A ", farm_id="f", plot_id="p", crop="cucumber")


def test_group_b_caller_timestamp_is_never_authorization_time(tmp_path, valid_jpeg):
    """An envelope with a far-future sent_at cannot override an expired trusted clock."""
    service, *_ = SUP.make_service(tmp_path, clock=SUP.make_clock("2026-12-14T14:00:00Z"))
    admission = SUP.make_admission()  # expires 12:10/13:00
    env = SUP.make_upload_envelope(valid_jpeg, version=F01.PROTOCOL_VERSION_V2)
    # sent_at in the fixture is 2026-01-02; the trusted clock is later than expiry.
    result = service.ingest(env, valid_jpeg, admission=admission)
    assert result.accepted is False
    assert result.reason_code == "CAPTURE_EXPIRED"


def test_group_b_clock_before_expiry_is_accepted(tmp_path, valid_jpeg):
    service, *_ = SUP.make_service(tmp_path, clock=SUP.make_clock("2026-12-14T12:00:00Z"))
    admission = SUP.make_admission()
    env = SUP.make_upload_envelope(valid_jpeg, version=F01.PROTOCOL_VERSION_V2)
    result = service.ingest(env, valid_jpeg, admission=admission)
    assert result.accepted is True


def test_group_b_trusted_clock_requires_explicit_offset():
    with pytest.raises(ADM.AdmissionRefused):
        ADM.TrustedClock("2026-12-14T12:00:00").now()
    with pytest.raises(ADM.AdmissionRefused):
        ADM.TrustedClock("").now()


def test_group_b_v1_metadata_claim_cannot_bypass_operational_cap(tmp_path, valid_jpeg):
    """Legacy v1 has no metadata byte cap; the service still enforces 15,728,640 raw bytes."""
    exact_cap_jpeg = SUP.pad_jpeg_with_com(valid_jpeg, SUP.JPEG.OPERATIONAL_MAX_RAW_BYTES)
    assert len(exact_cap_jpeg) == SUP.JPEG.OPERATIONAL_MAX_RAW_BYTES
    over = SUP.pad_jpeg_with_com(valid_jpeg, SUP.JPEG.OPERATIONAL_MAX_RAW_BYTES + 1)
    service, *_ = SUP.make_service(tmp_path)
    admission = SUP.make_admission(version=F01.PROTOCOL_VERSION)
    env = SUP.make_upload_envelope(over, version=F01.PROTOCOL_VERSION)
    # F01 v1 accepts the metadata byte_length (no v1 cap)
    validated = F01.validate_message(
        env, expected_deployment=SUP.DEPLOYMENT, expected_protocol_version=F01.PROTOCOL_VERSION
    )
    assert validated.body.byte_length == len(over) > F01.MAX_IMAGE_BYTES_V2
    result = service.ingest(env, over, admission=admission)
    assert result.accepted is False
    assert result.reason_code == "RAW_BYTES_OVER_LIMIT"


def test_group_b_v2_metadata_cap_rejected_before_raw_cap(tmp_path):
    """v2 metadata claiming >15MiB is rejected by the frozen F01 contract."""
    service, *_ = SUP.make_service(tmp_path)
    payload = SUP.generate_valid_jpeg()
    env = SUP.make_upload_envelope(
        payload, version=F01.PROTOCOL_VERSION_V2,
        byte_length=F01.MAX_IMAGE_BYTES_V2 + 1,
    )
    admission = SUP.make_admission(version=F01.PROTOCOL_VERSION_V2)
    result = service.ingest(env, payload, admission=admission)
    assert result.accepted is False
    assert result.reason_code == "CONTRACT_REJECTED"


def test_group_b_media_type_must_be_exactly_image_jpeg(tmp_path, valid_jpeg):
    """A non-JPEG media_type claim cannot be accepted even with a valid JPEG body."""
    service, *_ = SUP.make_service(tmp_path)
    admission = SUP.make_admission()
    # The frozen F01 grammar rejects media_type != image/jpeg at the contract layer.
    from scripts.parallel.p6_camera_inference import p6_contract_seam as SEAM

    env = SUP.make_upload_envelope(valid_jpeg, version=F01.PROTOCOL_VERSION_V2, media_type="image/png")
    result = service.ingest(env, valid_jpeg, admission=admission)
    assert result.accepted is False
    assert result.reason_code == "CONTRACT_REJECTED"
    assert SUP.JPEG.ALLOWED_MEDIA_TYPE == "image/jpeg"


def test_group_b_wrong_kind_message_rejected(tmp_path, valid_jpeg):
    """An F01 heartbeat (valid envelope) is not an upload."""
    import json as _json

    service, *_ = SUP.make_service(tmp_path)
    admission = SUP.make_admission()
    fixture = SUP.pytest_fixture_positive(F01.PROTOCOL_VERSION_V2)
    hb = _json.dumps(fixture["heartbeat"])
    result = service.ingest(hb, valid_jpeg, admission=admission)
    assert result.accepted is False
    assert result.reason_code == "WRONG_KIND"


def test_group_b_no_silent_protocol_downgrade(tmp_path, valid_jpeg):
    """Selected protocol v2 must reject a v1-framed envelope; no fallback."""
    service, *_ = SUP.make_service(tmp_path)
    admission = SUP.make_admission(version=F01.PROTOCOL_VERSION_V2)
    env_v1 = SUP.make_upload_envelope(valid_jpeg, version=F01.PROTOCOL_VERSION)
    result = service.ingest(env_v1, valid_jpeg, admission=admission)
    assert result.accepted is False
    assert result.reason_code == "CONTRACT_REJECTED"
