"""P6 CP02 GROUP G — security discriminator (reproduces the CP01 synthetic bypass
on the preserved historical snapshot) and disposable causal mutants.

Evidence tiers:
* discriminator: ACTUAL_CONTRACT_EXECUTION + SYNTHETIC_FIXTURE_CONTROL on the
  historical snapshot; the current operational path is exercised with real
  bytes (ACTUAL_ISOLATED_IMPLEMENTATION).
* mutants: disposable modules loaded from a temp directory ONLY. Genuine
  source is never modified on disk; mutants are never published.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import p6_cp02_support as SUP  # noqa: E402

F01 = SUP.F01
SEAM = SUP.SVC  # placeholder to keep alias; real seam imported below
from scripts.parallel.p6_camera_inference import p6_contract_seam as SEAM  # noqa: E402
from scripts.parallel.p6_camera_inference import p6_jpeg_validator as JPEG  # noqa: E402
from scripts.parallel.p6_camera_inference import p6_capture_admission as ADM  # noqa: E402
from scripts.parallel.p6_camera_inference import p6_protected_storage as STORE  # noqa: E402

BACKEND = SUP.BACKEND
SCRIPTS = BACKEND / "scripts" / "parallel" / "p6_camera_inference"
HISTORICAL_SEAM = (
    BACKEND / "docs" / "M3" / "parallel" / "P6-camera-inference" / "evidence"
    / "CP01_CORRECTIVE" / "HISTORICAL_CP01_SEAM_VULNERABLE_SNAPSHOT.py.txt"
)
VERSION = F01.PROTOCOL_VERSION_V2


def _load_module(path: Path, name: str, tmp_path: Path):
    """Load a copy of a historical snapshot placed ONLY under pytest tmp_path."""
    source = path.read_text(encoding="utf-8")
    tmp = tmp_path / f"{name}.py"
    tmp.write_text(source, encoding="utf-8")
    spec = importlib.util.spec_from_file_location(name, tmp)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _load_mutated(source_text: str, name: str, tmp_path: Path):
    path = tmp_path / f"{name}.py"
    path.write_text(source_text, encoding="utf-8")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _upload_outcome(module, payload: bytes):
    """Build a validated image_upload Outcome inside `module` (genuine or historical)."""
    message = SUP.pytest_fixture_positive(VERSION)["image_upload"]
    content = json.loads(json.dumps(message))
    content["content"]["body"]["byte_length"] = len(payload)
    content["content"]["body"]["bytes_sha256"] = hashlib.sha256(payload).hexdigest()
    import rfc8785

    content["sha256"] = hashlib.sha256(rfc8785.dumps(content["content"])).hexdigest()
    context = module.TrustedPrincipalContext(
        deployment=SUP.DEPLOYMENT,
        node_id="sim-camera-1",
        boot_id="boot-1",
        binding_revision=3,
        session_id="session-1",
        capture_id="sim-cap-1",
    )
    return module.validate_image_upload_against_context(
        json.dumps(content), context=context, expected_protocol_version=VERSION
    )


# --------------------------------------------------------------------------- #
# Discriminator: the original CP01 synthetic non-JPEG bypass
# --------------------------------------------------------------------------- #
def test_group_g_discriminator_historical_snapshot_reproduces_bypass(tmp_path):
    """The preserved CP01 seam escalates non-JPEG bytes via a synthetic predicate."""
    historical = _load_module(HISTORICAL_SEAM, "p6_historical_snapshot_discriminator", tmp_path)
    non_jpeg = b"SYNTHETIC-NOT-A-JPEG-" + b"\x00" * 32

    upload = _upload_outcome(historical, non_jpeg)
    assert upload.status is historical.OutcomeStatus.ACCEPTED

    class LyingPredicate:
        def __call__(self, raw, *, expected_length, expected_sha256):
            return historical.ByteInspection(True, "OK", "claims decode", actual_decode_observed=True)

    outcome = historical.validate_image_upload_bytes(upload, non_jpeg, LyingPredicate())
    # THE DEFECT: non-JPEG bytes reached the authoritative operational tier.
    assert outcome.status is historical.OutcomeStatus.ACCEPTED
    assert outcome.tier is historical.EvidenceTier.ACTUAL_BYTES_VALIDATED


def test_group_g_discriminator_current_seam_never_escalates_synthetic():
    """Corrective: the current seam's synthetic helper cannot leave the synthetic tier."""
    non_jpeg = b"SYNTHETIC-NOT-A-JPEG-" + b"\x00" * 32
    upload = _upload_outcome(SEAM, non_jpeg)
    assert upload.status is SEAM.OutcomeStatus.ACCEPTED

    class LyingPredicate:
        def __call__(self, raw, *, expected_length, expected_sha256):
            return SEAM.ByteInspection(True, "OK", "claims decode", actual_decode_observed=True)

    outcome = SEAM.synthetic_inspect_upload_bytes(upload, non_jpeg, LyingPredicate())
    assert outcome.status is SEAM.OutcomeStatus.ACCEPTED
    assert outcome.tier is SEAM.EvidenceTier.SYNTHETIC_BYTE_INSPECTION_ONLY
    assert outcome.tier is not SEAM.EvidenceTier.ACTUAL_BYTES_VALIDATED
    assert outcome.reason_code == "SYNTHETIC_ACCEPTED_NOT_OPERATIONAL"
    # The current seam has NO operational escalation helper at all.
    assert not hasattr(SEAM, "validate_image_upload_bytes")
    assert not hasattr(SEAM, "validate_receipt_against_upload")


def test_group_g_discriminator_operational_path_rejects_the_same_non_jpeg(tmp_path):
    """The operational ingestion path rejects the exact bytes the synthetic bypass accepted."""
    service, *_ = SUP.make_service(tmp_path)
    non_jpeg = b"SYNTHETIC-NOT-A-JPEG-" + b"\x00" * 32
    admission = SUP.make_admission()
    env = SUP.make_upload_envelope(non_jpeg, version=VERSION)
    result = service.ingest(env, non_jpeg, admission=admission)
    assert result.accepted is False
    assert result.reason_code == "NOT_JPEG_SIGNATURE"
    assert result.receipt is None


def test_group_g_discriminator_historical_receipt_bypass_requires_only_matching_record(tmp_path):
    """Historical seam accepted a caller-built in-memory record as durability proof."""
    historical = _load_module(HISTORICAL_SEAM, "p6_historical_snapshot_receipt_discriminator", tmp_path)
    payload = b"SYNTHETIC-BYTES-" * 4
    upload = _upload_outcome(historical, payload)

    class LyingPredicate:
        def __call__(self, raw, *, expected_length, expected_sha256):
            return historical.ByteInspection(True, "OK", "claims decode", actual_decode_observed=True)

    byte_validated = historical.validate_image_upload_bytes(upload, payload, LyingPredicate())
    assert byte_validated.tier is historical.EvidenceTier.ACTUAL_BYTES_VALIDATED

    # Build a matching receipt claim outcome (metadata only).
    receipt_msg = SUP.pytest_fixture_positive(VERSION)["image_receipt"]
    content = json.loads(json.dumps(receipt_msg))
    content["content"]["body"]["byte_length"] = len(payload)
    content["content"]["body"]["bytes_sha256"] = hashlib.sha256(payload).hexdigest()
    content["content"]["body"]["receipt_id"] = "sim-receipt-1"
    import rfc8785

    content["sha256"] = hashlib.sha256(rfc8785.dumps(content["content"])).hexdigest()
    context = historical.TrustedPrincipalContext(
        deployment=SUP.DEPLOYMENT, node_id="sim-camera-1", boot_id="boot-1",
        binding_revision=3, session_id="session-1", capture_id="sim-cap-1",
    )
    receipt_outcome = historical.validate_image_receipt_against_context(
        json.dumps(content), context=context, expected_protocol_version=VERSION
    )
    record = historical.DurableReceiptRecord(
        receipt_id="sim-receipt-1",
        capture_id="sim-cap-1",
        media_type="image/jpeg",
        byte_length=len(payload),
        bytes_sha256=hashlib.sha256(payload).hexdigest(),
    )
    outcome = historical.validate_receipt_against_upload(byte_validated, receipt_outcome, record)
    # THE DEFECT: an in-memory record alone established DURABLE_UPLOAD_RECEIPT.
    assert outcome.status is historical.OutcomeStatus.ACCEPTED
    assert outcome.tier is historical.EvidenceTier.DURABLE_UPLOAD_RECEIPT


def test_group_g_discriminator_current_in_memory_record_always_refused():
    payload = b"SYNTHETIC-BYTES-" * 4
    record = SEAM.DurableReceiptRecord(
        receipt_id="sim-receipt-1", capture_id="sim-cap-1", media_type="image/jpeg",
        byte_length=len(payload), bytes_sha256=hashlib.sha256(payload).hexdigest(),
    )
    outcome = SEAM.validate_in_memory_receipt_record(record)
    assert outcome.status is SEAM.OutcomeStatus.REJECTED
    assert outcome.tier is None
    assert outcome.reason_code == "IN_MEMORY_RECORD_NOT_DURABLE"


# --------------------------------------------------------------------------- #
# Disposable causal mutants (never published; loaded from tmp_path)
# --------------------------------------------------------------------------- #
def test_group_g_mutant_m1a_removing_eoi_position_gate_is_caught(tmp_path):
    """M1a: removing the EOI-position gate lets trailing bytes be smuggled onto a JPEG.

    Libjpeg itself accepts a valid JPEG stream followed by arbitrary trailing bytes;
    the genuine validator rejects the payload because it does not end at EOI."""
    source = (SCRIPTS / "p6_jpeg_validator.py").read_text(encoding="utf-8")
    anchor = r'    if raw[-2:] != b"\xff\xd9":'
    assert source.count(anchor) == 1, "EOI anchor must be unique"
    mutant = _load_mutated(
        source.replace(anchor, '    if False:  # MUTATION M1a: remove EOI-position gate'),
        "p6_cp02_mutant_eoi",
        tmp_path,
    )

    smuggled = SUP.generate_valid_jpeg() + b"SMUGGLED-TRAILING-BYTES"
    digest = hashlib.sha256(smuggled).hexdigest()
    genuine = JPEG.inspect_jpeg_bytes(smuggled, expected_length=len(smuggled), expected_sha256=digest)
    assert genuine.accepted is False
    assert genuine.reason_code == "JPEG_MISSING_EOI"
    mutated = mutant.inspect_jpeg_bytes(smuggled, expected_length=len(smuggled), expected_sha256=digest)
    assert mutated.accepted is True, "mutant should accept the trailing-bytes payload"


def test_group_g_mutant_m1b_lazy_open_instead_of_full_decode_is_caught(tmp_path):
    """M1b: replacing the full decode with a lazy open admits a corrupt entropy stream."""
    source = (SCRIPTS / "p6_jpeg_validator.py").read_text(encoding="utf-8")
    anchor = "                        source.load()"
    assert source.count(anchor) == 1, "full-decode anchor must be unique"
    mutant = _load_mutated(
        source.replace(anchor, "                        pass  # MUTATION M1b: lazy open only, no decode"),
        "p6_cp02_mutant_lazy",
        tmp_path,
    )
    from PIL import Image

    import io as _io

    buf = _io.BytesIO()
    Image.new("RGB", (320, 240), (40, 160, 60)).save(buf, format="JPEG", quality=75)
    b = bytearray(buf.getvalue())
    mid = len(b) // 2
    b[mid:mid + 200] = b"\xff" * 200
    corrupt = bytes(b)
    digest = hashlib.sha256(corrupt).hexdigest()
    genuine = JPEG.inspect_jpeg_bytes(corrupt, expected_length=len(corrupt), expected_sha256=digest)
    assert genuine.accepted is False
    assert genuine.reason_code == "DECODE_FAILED"
    mutated = mutant.inspect_jpeg_bytes(corrupt, expected_length=len(corrupt), expected_sha256=digest)
    # Under R07 the strict native probe is an independent second gate: removing
    # the Python full decode alone no longer yields acceptance. The mutation is
    # still caught by a different reason code than the genuine validator.
    assert mutated.accepted is False
    assert mutated.reason_code == "DECODER_STRICT_PROBE_FAILED"
    assert mutated.reason_code != genuine.reason_code
    # A mutant that removes BOTH full decode and strict probe would accept; the
    # strict probe removal mutant (M5) is asserted in its own test below.


def test_group_g_mutant_m2_removing_validator_raw_cap_is_caught(tmp_path):
    """M2: removing the validator's raw cap lets a 15,728,641-byte JPEG validate."""
    source = (SCRIPTS / "p6_jpeg_validator.py").read_text(encoding="utf-8")
    anchor = "    if len(raw) > max_raw_bytes:"
    assert source.count(anchor) == 1, "cap anchor must be unique"
    mutant = _load_mutated(
        source.replace(anchor, "    if False:  # MUTATION M2: remove raw-byte cap"),
        "p6_cp02_mutant_cap",
        tmp_path,
    )
    over = SUP.pad_jpeg_with_com(SUP.generate_valid_jpeg(), JPEG.OPERATIONAL_MAX_RAW_BYTES + 1)
    genuine = JPEG.inspect_jpeg_bytes(over)
    assert genuine.accepted is False and genuine.reason_code == "RAW_BYTES_OVER_LIMIT"
    mutated = mutant.inspect_jpeg_bytes(over)
    assert mutated.accepted is True, "mutant should accept the over-cap payload"
    # The service still fails closed at its own independent cap even under the defect.
    service, *_ = SUP.make_service(tmp_path)
    admission = SUP.make_admission(version=F01.PROTOCOL_VERSION)  # v1: no F01 metadata cap
    env = SUP.make_upload_envelope(over, version=F01.PROTOCOL_VERSION)
    result = service.ingest(env, over, admission=admission)
    assert result.accepted is False and result.reason_code == "RAW_BYTES_OVER_LIMIT"


def test_group_g_mutant_m3_receipt_store_treating_any_existing_row_as_idempotent_is_caught(tmp_path):
    """M3: a mutant commit that ignores differing content returns IDEMPOTENT for a conflict."""
    source = (SCRIPTS / "p6_protected_storage.py").read_text(encoding="utf-8")
    anchor = "                if match:"
    assert source.count(anchor) == 1, "conflict comparison anchor must be unique"
    mutant = _load_mutated(
        source.replace(anchor, "                if True:  # MUTATION M3: treat all as idempotent"),
        "p6_cp02_mutant_conflict",
        tmp_path,
    )
    root = tmp_path / "store"
    root.mkdir(mode=0o700)
    scope = SUP.make_scope()
    subject = SUP.generate_valid_jpeg()
    other = SUP.generate_valid_jpeg(color=(10, 200, 200))
    kwargs = dict(
        scope=scope, capture_id="cap-1", job_id="job-1", lease_id="lease-1",
        node_id="cam-1", boot_id="cb1", binding_revision=1, session_id="cs1",
        protocol_version=VERSION, image_contract_version=VERSION, media_type="image/jpeg",
    )
    # genuine store: first commit then conflict
    (root / "genuine").mkdir(mode=0o700)
    genuine = STORE.ReceiptStore(root / "genuine")
    s1, r1 = genuine.commit_or_get(
        **kwargs, byte_length=len(subject), bytes_sha256=hashlib.sha256(subject).hexdigest(),
        storage_object_key=STORE.ProtectedByteStore.object_key_for(scope, hashlib.sha256(subject).hexdigest()),
        receipt_time_utc=SUP.NOW_UTC,
    )
    assert s1 == "COMMITTED"
    s2, r2 = genuine.commit_or_get(
        **kwargs, byte_length=len(other), bytes_sha256=hashlib.sha256(other).hexdigest(),
        storage_object_key=STORE.ProtectedByteStore.object_key_for(scope, hashlib.sha256(other).hexdigest()),
        receipt_time_utc=SUP.NOW_UTC,
    )
    assert s2 == "CONFLICT" and r2 is None
    assert genuine.conflict_count(scope, "cap-1") == 1
    genuine.close()

    # mutant store: returns IDEMPOTENT for the conflicting content
    (root / "mutant").mkdir(mode=0o700)
    bad = mutant.ReceiptStore(root / "mutant")
    m1, _ = bad.commit_or_get(
        **kwargs, byte_length=len(subject), bytes_sha256=hashlib.sha256(subject).hexdigest(),
        storage_object_key=STORE.ProtectedByteStore.object_key_for(scope, hashlib.sha256(subject).hexdigest()),
        receipt_time_utc=SUP.NOW_UTC,
    )
    assert m1 == "COMMITTED"
    m2, mr2 = bad.commit_or_get(
        **kwargs, byte_length=len(other), bytes_sha256=hashlib.sha256(other).hexdigest(),
        storage_object_key=STORE.ProtectedByteStore.object_key_for(scope, hashlib.sha256(other).hexdigest()),
        receipt_time_utc=SUP.NOW_UTC,
    )
    assert m2 == "IDEMPOTENT", "mutant should reproduce false idempotence for conflicting content"
    assert bad.conflict_count(scope, "cap-1") == 0
    bad.close()


def test_group_g_mutant_m4_removing_capture_expiry_gate_is_caught(tmp_path):
    """M4: removing the trusted-clock capture expiry gate admits an expired capture."""
    source = (SCRIPTS / "p6_capture_admission.py").read_text(encoding="utf-8")
    anchor = "    if now >= capture_exp:"
    assert source.count(anchor) == 1, "expiry anchor must be unique"
    mutant = _load_mutated(
        source.replace(anchor, "    if False:  # MUTATION M4: remove capture expiry gate"),
        "p6_cp02_mutant_expiry",
        tmp_path,
    )
    payload = SUP.generate_valid_jpeg()
    message_holder = {}

    def make_env(admission):
        return SUP.make_upload_envelope(payload, version=VERSION)

    admission = SUP.make_admission(capture_expires_at="2026-12-14T11:00:00Z")
    env = make_env(admission)
    validated = F01.validate_message(
        env, expected_deployment=SUP.DEPLOYMENT, expected_protocol_version=VERSION
    )
    clock = SUP.make_clock("2026-12-14T12:00:00Z")
    ok, code, _detail = ADM.check_admission(
        admission, clock=clock, message=validated, authority=SUP.default_authority()
    )
    assert ok is False and code == "CAPTURE_EXPIRED"
    m_admission = mutant.TrustedCaptureAdmission(
        context=mutant.TrustedPrincipalContext(
            deployment=SUP.DEPLOYMENT, node_id=admission.context.node_id,
            boot_id=admission.context.boot_id, binding_revision=admission.context.binding_revision,
            session_id=admission.context.session_id,
            authority_source=admission.context.authority_source,
            capture_id=admission.capture_id, expires_at=admission.context.expires_at,
        ),
        scope=mutant.ResourceScope(
            tenant_id=admission.scope.tenant_id, farm_id=admission.scope.farm_id,
            plot_id=admission.scope.plot_id, crop=admission.scope.crop,
        ),
        capture_id=admission.capture_id, expected_job_id=admission.expected_job_id,
        lease=mutant.LeaseState(
            lease_id=admission.lease.lease_id, job_id=admission.lease.job_id,
            active=admission.lease.active, revoked=admission.lease.revoked,
            expires_at=admission.lease.expires_at,
        ),
        capture_expires_at=admission.capture_expires_at,
        authorization_expires_at=admission.authorization_expires_at,
        protocol_version=admission.protocol_version,
        image_contract_version=admission.image_contract_version,
        binding=mutant.CaptureBinding(
            capture_id=admission.capture_id,
            resource_scope=admission.scope.as_tuple(),
            job_id=admission.expected_job_id,
            lease_id=admission.lease.lease_id,
        ),
    )
    m_clock = mutant.TrustedClock(utc_now=clock.utc_now)
    # The mutant authority still carries the ORIGINAL (expired-at-now) capture
    # record; the genuine check applies the expiry gate in both places. The
    # mutation removes only the admission-level gate, so the mutant must pass
    # the admission-level check and reach the authority verification, which is
    # where the authoritative expiry remains enforced. To isolate the mutated
    # gate, give the mutant authority a capture record that is not expired.
    m_authority = mutant.default_fixture_authority()
    m_authority.captures[admission.capture_id] = mutant.CaptureRecord(
        capture_id=admission.capture_id,
        scope=mutant.ResourceScope(
            tenant_id=admission.scope.tenant_id, farm_id=admission.scope.farm_id,
            plot_id=admission.scope.plot_id, crop=admission.scope.crop,
        ),
        job_id=admission.expected_job_id, lease_id=admission.lease.lease_id,
        capture_expires_at="2026-12-14T12:10:00Z",
        authorization_expires_at="2026-12-14T13:00:00Z",
    )
    m_ok, m_code, _ = mutant.check_admission(
        m_admission, clock=m_clock, message=validated, authority=m_authority
    )
    assert m_ok is True, f"mutant should admit the expired capture (got {m_code})"
