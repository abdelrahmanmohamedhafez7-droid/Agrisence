"""P6 CP02-CORRECTIVE — P6-R05 receipt identity conservation.

One identity policy (`p6_protected_storage.RECEIPT_IDENTITY_FIELDS` /
`identities_match`) is enforced in the pre-check, inside the transaction
(races), on the retry result, in the authoritative scoped read, and in the CP03
handoff. Every identity-field discriminator must turn a cross-identity retry
into a CONFLICT with the exact mismatched field named; lease renewal and
session reconnect (NOT identity fields) must stay idempotent.

Evidence tier: ACTUAL_ISOLATED_IMPLEMENTATION (real SQLite + filesystem in a
disposable tmp directory).
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import p6_cp02_support as SUP  # noqa: E402

F01 = SUP.F01
STORE = SUP.STORE
ADM = SUP.ADM
V2 = F01.PROTOCOL_VERSION_V2
V3 = F01.PROTOCOL_VERSION_V3


@pytest.fixture(scope="module")
def valid_jpeg() -> bytes:
    return SUP.generate_valid_jpeg()


def _identity_kwargs(scope, digest, key, **overrides):
    base = dict(
        scope=scope, capture_id="cap-1", job_id="job-1", lease_id="lease-1",
        node_id="cam-1", boot_id="cb1", binding_revision=1, session_id="cs1",
        protocol_version=V2, image_contract_version=V2, media_type="image/jpeg",
        storage_object_key=key,
    )
    base.update(overrides)
    return base


def _commit(store, scope, digest, length, key, **overrides):
    kwargs = _identity_kwargs(scope, digest, key, **overrides)
    return store.commit_or_get(
        **kwargs, byte_length=overrides.pop("byte_length", length),
        bytes_sha256=overrides.pop("bytes_sha256", digest),
        receipt_time_utc=SUP.NOW_UTC,
    )


def test_r05_every_identity_field_is_a_conflict_discriminator(tmp_path, valid_jpeg):
    """Changing ANY identity field of a retry -> CONFLICT naming that field."""
    root = tmp_path / "store"
    root.mkdir(mode=0o700)
    rs = STORE.ReceiptStore(root)
    scope = SUP.make_scope()
    digest = hashlib.sha256(valid_jpeg).hexdigest()
    key = STORE.ProtectedByteStore.object_key_for(scope, digest)
    other = SUP.generate_valid_jpeg(color=(10, 200, 200))
    other_digest = hashlib.sha256(other).hexdigest()
    other_key = STORE.ProtectedByteStore.object_key_for(scope, other_digest)

    status, first = _commit(rs, scope, digest, len(valid_jpeg), key)
    assert status == "COMMITTED"

    discriminators = [
        ("job_id", {"job_id": "job-2"}),
        ("node_id", {"node_id": "node-b"}),
        ("boot_id", {"boot_id": "b9"}),
        ("binding_revision", {"binding_revision": 2}),
        ("protocol_version", {"protocol_version": V3}),
        ("image_contract_version", {"image_contract_version": V3}),
        ("media_type", {"media_type": "image/png"}),
        ("byte_length", {"byte_length": len(valid_jpeg) + 1}),
        ("bytes_sha256", {"bytes_sha256": other_digest}),
        ("storage_object_key", {"storage_object_key": other_key}),
    ]
    for field, override in discriminators:
        kwargs = dict(
            scope=scope, capture_id="cap-1", job_id="job-1", lease_id="lease-1",
            node_id="cam-1", boot_id="cb1", binding_revision=1, session_id="cs1",
            protocol_version=V2, image_contract_version=V2, media_type="image/jpeg",
            storage_object_key=key, bytes_sha256=digest, byte_length=len(valid_jpeg),
        )
        kwargs.update(override)
        s, r = rs.commit_or_get(**kwargs, receipt_time_utc=SUP.NOW_UTC)
        assert s == "CONFLICT", (field, s)
        assert r is None
        rows = rs.list_conflicts(scope, "cap-1")
        assert rows[-1]["mismatch_field"] == field, (field, rows[-1]["mismatch_field"])

    # The original receipt and conflict count are intact and scoped.
    stored = rs.lookup(scope, "cap-1")
    assert stored.receipt_id == first.receipt_id
    assert stored.bytes_sha256 == digest
    assert rs.conflict_count(scope, "cap-1") == len(discriminators)
    assert rs.conflict_count(SUP.make_scope(tenant_id="tenant-z"), "cap-1") == 0
    rs.close()


def test_r05_lease_renewal_and_session_reconnect_remain_idempotent(tmp_path, valid_jpeg):
    """lease_id and session_id are NOT identity fields (proposed semantics).

    A lease renewal (new lease_id for the same job) or a camera reconnect (new
    owner-supplied session_id) must not be treated as conflicting content.
    """
    root = tmp_path / "store"
    root.mkdir(mode=0o700)
    rs = STORE.ReceiptStore(root)
    scope = SUP.make_scope()
    digest = hashlib.sha256(valid_jpeg).hexdigest()
    key = STORE.ProtectedByteStore.object_key_for(scope, digest)
    s1, r1 = _commit(rs, scope, digest, len(valid_jpeg), key)
    assert s1 == "COMMITTED"
    # Lease renewal: new lease id, same job.
    s2, r2 = _commit(rs, scope, digest, len(valid_jpeg), key, lease_id="lease-2")
    assert s2 == "IDEMPOTENT" and r2.receipt_id == r1.receipt_id
    # Reconnect: new session id.
    s3, r3 = _commit(rs, scope, digest, len(valid_jpeg), key, session_id="cs9")
    assert s3 == "IDEMPOTENT" and r3.receipt_id == r1.receipt_id
    # Both together.
    s4, r4 = _commit(rs, scope, digest, len(valid_jpeg), key, lease_id="lease-3", session_id="cs10")
    assert s4 == "IDEMPOTENT" and r4.receipt_id == r1.receipt_id
    assert rs.conflict_count(scope, "cap-1") == 0
    rs.close()


def test_r05_identity_policy_constant_covers_the_full_record(tmp_path):
    """The single policy names every stored identity column except the excluded ones."""
    expected = {
        "scope", "capture_id", "job_id", "node_id", "boot_id", "binding_revision",
        "protocol_version", "image_contract_version", "media_type", "byte_length",
        "bytes_sha256", "storage_object_key",
    }
    assert set(STORE.RECEIPT_IDENTITY_FIELDS) == expected
    assert STORE.RECEIPT_IDENTITY_POLICY_VERSION == "p6-receipt-identity/1.0"
    # Excluded by policy (proposed semantics; not invented production semantics).
    for excluded in ("lease_id", "session_id", "receipt_id", "receipt_time_utc"):
        assert excluded not in STORE.RECEIPT_IDENTITY_FIELDS


def test_r05_service_precheck_conflict_names_the_field(tmp_path, valid_jpeg):
    """Cross-protocol retry through the service: pre-check CONFLICT before byte store."""
    service, bs, rs, root = SUP.make_service(tmp_path)
    admission_v2 = SUP.make_admission(version=V2)
    env = SUP.make_upload_envelope(valid_jpeg, version=V2)
    first = service.ingest(env, valid_jpeg, admission=admission_v2)
    assert first.accepted is True

    admission_v3 = SUP.make_admission(version=V3)
    env_v3 = SUP.make_upload_envelope(valid_jpeg, version=V3)
    second = service.ingest(env_v3, valid_jpeg, admission=admission_v3)
    assert second.accepted is False
    assert second.reason_code == "CAPTURE_CONFLICT"
    assert second.conflict_recorded is True
    assert second.conflict_field == "protocol_version"
    assert rs.conflict_count(admission_v2.scope, "cap-1") == 1
    # Original receipt untouched; scoped read still serves the original bytes.
    assert rs.lookup(admission_v2.scope, "cap-1").receipt_id == first.receipt.receipt_id


def test_r05_conflict_race_transaction_check_uses_same_policy(tmp_path, valid_jpeg):
    """Two stores racing on one DB: in-transaction identity check yields CONFLICT."""
    root = tmp_path / "store"
    root.mkdir(mode=0o700)
    rs_a = STORE.ReceiptStore(root)
    rs_b = STORE.ReceiptStore(root)
    scope = SUP.make_scope()
    digest = hashlib.sha256(valid_jpeg).hexdigest()
    key = STORE.ProtectedByteStore.object_key_for(scope, digest)
    s1, _ = _commit(rs_a, scope, digest, len(valid_jpeg), key)
    assert s1 == "COMMITTED"
    # Second connection (separate object, shared DB) retries with a different node.
    s2, r2 = _commit(rs_b, scope, digest, len(valid_jpeg), key, node_id="node-b")
    assert s2 == "CONFLICT" and r2 is None
    row = rs_b.list_conflicts(scope, "cap-1")[-1]
    assert row["mismatch_field"] == "node_id"
    rs_a.close()
    rs_b.close()


def test_r05_cross_identity_retry_reproducer_now_conflicts(tmp_path, valid_jpeg):
    """Exact D03 pre-fix reproducer (node-b/b9/rev2/s-9/v3) now returns CONFLICT."""
    root = tmp_path / "store"
    root.mkdir(mode=0o700)
    rs = STORE.ReceiptStore(root)
    scope = SUP.make_scope()
    digest = hashlib.sha256(valid_jpeg).hexdigest()
    key = STORE.ProtectedByteStore.object_key_for(scope, digest)
    s1, r1 = _commit(rs, scope, digest, len(valid_jpeg), key)
    assert s1 == "COMMITTED" and r1 is not None
    s2, r2 = _commit(
        rs, scope, digest, len(valid_jpeg), key,
        node_id="node-b", boot_id="b9", binding_revision=2, session_id="s-9",
        protocol_version=V3, image_contract_version=V3,
    )
    assert s2 == "CONFLICT", "pre-fix defect returned IDEMPOTENT with the old receipt"
    assert r2 is None
    assert rs.list_conflicts(scope, "cap-1")[-1]["mismatch_field"] == "node_id"
    rs.close()


def test_r05_handoff_carries_identity_policy_and_fields(tmp_path, valid_jpeg):
    service, bs, rs, root = SUP.make_service(tmp_path)
    admission = SUP.make_admission()
    env = SUP.make_upload_envelope(valid_jpeg, version=V2)
    result = service.ingest(env, valid_jpeg, admission=admission)
    assert result.accepted is True
    h = result.handoff
    assert h["receipt_identity_policy"] == STORE.RECEIPT_IDENTITY_POLICY_VERSION
    assert h["receipt_identity_fields"] == list(STORE.RECEIPT_IDENTITY_FIELDS)
    assert h["receipt_status"] == "durable"
    assert h["authority_id"] == ADM.FIXTURE_CAPTURE_AUTHORITY_SOURCE
    assert any(
        "durable receipt identity" in r for r in h["requires_worker_revalidation"]
    )


def test_r05_identities_match_reports_first_differing_field():
    base = dict(
        scope=("t", "f", "p", "cucumber"), capture_id="cap-1", job_id="job-1",
        node_id="n", boot_id="b", binding_revision=1, protocol_version=V2,
        image_contract_version=V2, media_type="image/jpeg", byte_length=1,
        bytes_sha256="0" * 64, storage_object_key="k",
    )
    ok, field = STORE.identities_match(base, dict(base))
    assert ok is True and field == ""
    changed = dict(base, job_id="job-2")
    ok2, field2 = STORE.identities_match(base, changed)
    assert ok2 is False and field2 == "job_id"
    # Deterministic order: scope is checked before capture_id etc.
    both = dict(base, capture_id="cap-2", scope=("t", "f", "p", "tomato"))
    ok3, field3 = STORE.identities_match(base, both)
    assert ok3 is False and field3 == "scope"
