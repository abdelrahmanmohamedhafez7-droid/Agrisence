"""P6 CP02-CORRECTIVE — §7 focused discriminators for P6-R05..R09.

Disposable causal mutants (M5–M9), one per corrective invariant:
* M5  receipt identity comparison removed   (P6-R05)
* M6  private-root validation removed       (P6-R06)
* M7  approved-decoder gate removed         (P6-R07)
* M8  authoritative read authorization bypassed (P6-R08)
* M9  in-transaction idempotence bypassed   (P6-R05)

Mutants are loaded ONLY from pytest `tmp_path`; the genuine source on disk is
never modified and mutants are never published. Each mutant must reproduce the
defect (defect accepted by mutant), while the genuine module refuses it.

Evidence tier: ACTUAL_ISOLATED_IMPLEMENTATION.
"""

from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import p6_cp02_support as SUP  # noqa: E402

SCRIPTS = SUP.BACKEND / "scripts" / "parallel" / "p6_camera_inference"
STORE = SUP.STORE
JPEG = SUP.JPEG
ADM = SUP.ADM
F01 = SUP.F01
V2 = F01.PROTOCOL_VERSION_V2


def _load_mutated(source_text: str, name: str, tmp_path: Path):
    path = tmp_path / f"{name}.py"
    path.write_text(source_text, encoding="utf-8")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _unique_replace(source: str, anchor: str, replacement: str) -> str:
    count = source.count(anchor)
    assert count == 1, f"mutation anchor must be unique (found {count}): {anchor[:70]!r}"
    return source.replace(anchor, replacement)


@pytest.fixture(scope="module")
def valid_jpeg() -> bytes:
    return SUP.generate_valid_jpeg()


# --------------------------------------------------------------------------- #
# M5 — receipt identity comparison removed (P6-R05)
# --------------------------------------------------------------------------- #
def test_m5_identity_comparison_removed_reactivates_cross_identity_idempotence(tmp_path, valid_jpeg):
    source = (SCRIPTS / "p6_protected_storage.py").read_text(encoding="utf-8")
    anchor = (
        "                match, mismatch_field = identities_match(\n"
        "                    receipt_identity_of(existing_receipt), request\n"
        "                )"
    )
    mutant_text = _unique_replace(
        source, anchor,
        '                match, mismatch_field = True, ""  # MUTATION M5: comparison removed',
    )
    mutant = _load_mutated(mutant_text, "p6_mutant_m5_identity", tmp_path)

    def _seed(store_mod, name):
        root = tmp_path / name
        root.mkdir(mode=0o700)
        rs = store_mod.ReceiptStore(root)
        scope = SUP.ADM.ResourceScope(
            tenant_id="tenant-a", farm_id="farm-1", plot_id="plot-1", crop="cucumber"
        )
        digest = hashlib.sha256(valid_jpeg).hexdigest()
        key = mutant.ProtectedByteStore.object_key_for(scope, digest)
        base = dict(
            scope=scope, capture_id="cap-1", job_id="job-1", lease_id="lease-1",
            node_id="cam-1", boot_id="cb1", binding_revision=1, session_id="cs1",
            protocol_version=V2, image_contract_version=V2, media_type="image/jpeg",
            byte_length=len(valid_jpeg), bytes_sha256=digest,
            storage_object_key=key, receipt_time_utc=SUP.NOW_UTC,
        )
        s1, r1 = rs.commit_or_get(**base)
        cross = dict(base, node_id="node-b", binding_revision=2, protocol_version="f01-msg/3.0")
        s2, r2 = rs.commit_or_get(**cross)
        rs.close()
        return s1, r1, s2, r2

    # Genuine: cross-identity retry is CONFLICT.
    g_root = tmp_path / "genuine_m5"
    g_root.mkdir(mode=0o700)
    g_rs = STORE.ReceiptStore(g_root)
    scope = SUP.make_scope()
    digest = hashlib.sha256(valid_jpeg).hexdigest()
    key = STORE.ProtectedByteStore.object_key_for(scope, digest)
    base = dict(
        scope=scope, capture_id="cap-1", job_id="job-1", lease_id="lease-1",
        node_id="cam-1", boot_id="cb1", binding_revision=1, session_id="cs1",
        protocol_version=V2, image_contract_version=V2, media_type="image/jpeg",
        byte_length=len(valid_jpeg), bytes_sha256=digest,
        storage_object_key=key, receipt_time_utc=SUP.NOW_UTC,
    )
    s1, _ = g_rs.commit_or_get(**base)
    s2, r2 = g_rs.commit_or_get(**dict(base, node_id="node-b", binding_revision=2))
    assert s1 == "COMMITTED" and s2 == "CONFLICT" and r2 is None
    g_rs.close()

    # Mutant: the same cross-identity retry wrongly returns IDEMPOTENT.
    m_s1, m_r1, m_s2, m_r2 = _seed(mutant, "mutant_m5")
    assert m_s1 == "COMMITTED"
    assert m_s2 == "IDEMPOTENT", "mutant should reproduce the R05 defect"
    assert m_r2 is not None and m_r2.receipt_id == m_r1.receipt_id


# --------------------------------------------------------------------------- #
# M6 — private-root validation removed (P6-R06)
# --------------------------------------------------------------------------- #
def test_m6_private_root_validation_removed_accepts_0755_root(tmp_path):
    source = (SCRIPTS / "p6_protected_storage.py").read_text(encoding="utf-8")
    anchor = (
        '    if stat.S_IMODE(st.st_mode) != STORE_DIR_MODE:\n'
        '        raise StorageError(\n'
        '            "BAD_STORE_PERMISSIONS",\n'
        '            f"store root mode {oct(stat.S_IMODE(st.st_mode))} != {oct(STORE_DIR_MODE)}",\n'
        '        )'
    )
    mutant = _load_mutated(
        _unique_replace(source, anchor, "    pass  # MUTATION M6: root permission check removed"),
        "p6_mutant_m6_root", tmp_path,
    )
    import os

    loose = tmp_path / "loose_m6"
    loose.mkdir()
    os.chmod(loose, 0o755)
    # Genuine refuses.
    with pytest.raises(STORE.StorageError) as exc:
        STORE.ProtectedByteStore(loose)
    assert exc.value.code == "BAD_STORE_PERMISSIONS"
    # Mutant accepts the 0755 root (defect reproduced).
    m_store = mutant.ProtectedByteStore(loose)
    assert m_store.root == loose


# --------------------------------------------------------------------------- #
# M7 — approved-decoder gate removed (P6-R07)
# --------------------------------------------------------------------------- #
def test_m7_decoder_gate_removed_accepts_unapproved_pin(tmp_path, valid_jpeg):
    source = (SCRIPTS / "p6_jpeg_validator.py").read_text(encoding="utf-8")
    anchor = '    if not identity.get("approved"):'
    mutant = _load_mutated(
        _unique_replace(source, anchor, "    if False:  # MUTATION M7: decoder gate removed"),
        "p6_mutant_m7_decoder", tmp_path,
    )
    # Genuine with a mismatched pin: refused.
    real_pin = JPEG.APPROVED_DECODER_VERSION
    JPEG.APPROVED_DECODER_VERSION = "99.0.0"
    try:
        genuine_out = JPEG.inspect_jpeg_bytes(valid_jpeg)
        assert genuine_out.accepted is False
        assert genuine_out.reason_code == "DECODER_NOT_APPROVED"
    finally:
        JPEG.APPROVED_DECODER_VERSION = real_pin
    # Mutant with the same mismatched pin: gate removed -> accepted.
    m_real_pin = mutant.APPROVED_DECODER_VERSION
    mutant.APPROVED_DECODER_VERSION = "99.0.0"
    try:
        mutant_out = mutant.inspect_jpeg_bytes(valid_jpeg)
        assert mutant_out.accepted is True, "mutant should reproduce the R07 defect"
        assert mutant_out.decoder["approved"] is False
    finally:
        mutant.APPROVED_DECODER_VERSION = m_real_pin


# --------------------------------------------------------------------------- #
# M8 — authoritative read authorization bypassed (P6-R08)
# --------------------------------------------------------------------------- #
def test_m8_authoritative_read_bypass_serves_bytes_without_authority(tmp_path, valid_jpeg):
    source = (SCRIPTS / "p6_upload_service.py").read_text(encoding="utf-8")
    anchor = (
        '        if not ok or authorized is None:\n'
        '            raise STORE.StorageError("READ_NOT_AUTHORIZED", f"{code}: {detail}")'
    )
    replacement = (
        '        if not ok or authorized is None:\n'
        '            if admission is not None:  # MUTATION M8: bypass authority check\n'
        '                authorized = ADM.AuthorizedScope(\n'
        '                    capture_id=admission.capture_id, scope=admission.scope,\n'
        '                    job_id=admission.expected_job_id, lease_id=admission.lease.lease_id,\n'
        '                )\n'
        '            else:\n'
        '                raise STORE.StorageError("READ_NOT_AUTHORIZED", f"{code}: {detail}")'
    )
    mutant = _load_mutated(
        _unique_replace(source, anchor, replacement), "p6_mutant_m8_read", tmp_path,
    )

    def _seed_and_detach(service_mod, root, name):
        root.mkdir(mode=0o700)
        bs = service_mod.STORE.ProtectedByteStore(root)
        rs = service_mod.STORE.ReceiptStore(root)
        admission = SUP.make_admission()
        svc = service_mod.P6UploadIngestionService(
            byte_store=bs, receipt_store=rs, clock=SUP.make_clock(),
            authority=SUP.default_authority(),
        )
        env = SUP.make_upload_envelope(valid_jpeg, version=V2)
        res = svc.ingest(env, valid_jpeg, admission=admission)
        assert res.accepted is True
        svc.authority = None  # authority detached -> read must refuse
        return svc, admission, res.receipt.receipt_id

    # Genuine: without authority the read is refused.
    g_svc, g_adm, g_rid = _seed_and_detach(SUP.SVC, tmp_path / "genuine_m8", "genuine")
    with pytest.raises(STORE.StorageError) as exc:
        g_svc.read_scoped_bytes(admission=g_adm, receipt_id=g_rid)
    assert exc.value.code == "READ_NOT_AUTHORIZED"
    # Mutant: the same read is served WITHOUT owner authority (defect reproduced).
    m_svc, m_adm, m_rid = _seed_and_detach(mutant, tmp_path / "mutant_m8", "mutant")
    data = m_svc.read_scoped_bytes(admission=m_adm, receipt_id=m_rid)
    assert data == valid_jpeg, "mutant should reproduce the R08 bypass"


# --------------------------------------------------------------------------- #
# M9 — in-transaction idempotence check bypassed (P6-R05)
# --------------------------------------------------------------------------- #
def test_m9_txn_dedup_bypassed_turns_identical_retry_into_conflict(tmp_path, valid_jpeg):
    source = (SCRIPTS / "p6_protected_storage.py").read_text(encoding="utf-8")
    anchor = "                if match:"
    mutant = _load_mutated(
        _unique_replace(source, anchor, "                if False:  # MUTATION M9: txn dedup bypassed"),
        "p6_mutant_m9_dedup", tmp_path,
    )
    scope = SUP.make_scope()
    digest = hashlib.sha256(valid_jpeg).hexdigest()
    key = STORE.ProtectedByteStore.object_key_for(scope, digest)
    kwargs = dict(
        scope=scope, capture_id="cap-1", job_id="job-1", lease_id="lease-1",
        node_id="cam-1", boot_id="cb1", binding_revision=1, session_id="cs1",
        protocol_version=V2, image_contract_version=V2, media_type="image/jpeg",
        byte_length=len(valid_jpeg), bytes_sha256=digest,
        storage_object_key=key, receipt_time_utc=SUP.NOW_UTC,
    )
    # Genuine: identical retry is IDEMPOTENT.
    g_root = tmp_path / "genuine_m9"
    g_root.mkdir(mode=0o700)
    g_rs = STORE.ReceiptStore(g_root)
    assert g_rs.commit_or_get(**kwargs)[0] == "COMMITTED"
    assert g_rs.commit_or_get(**kwargs)[0] == "IDEMPOTENT"
    assert g_rs.conflict_count(scope, "cap-1") == 0
    g_rs.close()
    # Mutant: identical retry wrongly CONFLICTs and writes a false audit row.
    m_root = tmp_path / "mutant_m9"
    m_root.mkdir(mode=0o700)
    m_rs = mutant.ReceiptStore(m_root)
    assert m_rs.commit_or_get(**kwargs)[0] == "COMMITTED"
    m_status, m_receipt = m_rs.commit_or_get(**kwargs)
    assert m_status == "CONFLICT" and m_receipt is None, "mutant should reproduce R05 regression"
    assert m_rs.conflict_count(scope, "cap-1") == 1
    m_rs.close()
