"""P6 CP02-CORRECTIVE shared test support: deterministic JPEG fixtures, admission
and owner-authority fixtures.

FIXTURE PROVENANCE
------------------
* All JPEGs here are GENERATED test inputs synthesized deterministically with
  the repository-approved decoder (Pillow 13.0.0). They are NOT physical
  camera captures and NOT leaf photographs. Label: GENERATED_DETERMINISTIC_TEST_INPUT.
* Trusted admission contexts and the owner authority fixture are explicitly
  labelled P6_FIXTURE_CAPTURE_AUTHORITY_NOT_DEPLOYED_G01_G02 fixture values,
  not deployed P5/G01/G02 authority.
"""

from __future__ import annotations

import copy
import hashlib
import io
import json
import os
import struct
import sys
from pathlib import Path

import rfc8785

BACKEND = Path(__file__).resolve().parents[3]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from iot import f01_contracts as F01  # noqa: E402
from scripts.parallel.p6_camera_inference import p6_capture_admission as ADM  # noqa: E402
from scripts.parallel.p6_camera_inference import p6_jpeg_validator as JPEG  # noqa: E402
from scripts.parallel.p6_camera_inference import p6_protected_storage as STORE  # noqa: E402
from scripts.parallel.p6_camera_inference import p6_upload_service as SVC  # noqa: E402

DEPLOYMENT = F01.Deployment("simulation", "lab-sim")
FIXTURE_DIR = BACKEND / "tests" / "fixtures"
NOW_UTC = "2026-12-14T12:00:00Z"
CAPTURE_EXPIRES = "2026-12-14T12:10:00Z"
AUTH_EXPIRES = "2026-12-14T13:00:00Z"
LEASE_EXPIRES = "2026-12-14T12:30:00Z"

#: Deterministic malformed JPEG (P6-R07 reproducer): a 320x240 quality-75
#: JPEG truncated at len//2 with a syntactically valid EOI re-appended.
#: 916 bytes, sha256 b923a19d905d8b75e5d2ae52847bd28667ff54de8f2e90d6ba23afa80c3c4a61.
MALFORMED_TRUNCATED_WITH_EOI_SHA256 = (
    "b923a19d905d8b75e5d2ae52847bd28667ff54de8f2e90d6ba23afa80c3c4a61"
)
MALFORMED_TRUNCATED_WITH_EOI_LENGTH = 916


def pytest_fixture_positive(version: str) -> dict:
    name = {F01.PROTOCOL_VERSION: "f01_d2",
            F01.PROTOCOL_VERSION_V2: "f01_e2a",
            F01.PROTOCOL_VERSION_V3: "f01_e2r1"}[version]
    return json.loads((FIXTURE_DIR / name / "positive.json").read_text("utf-8"))


def generate_valid_jpeg(width: int = 320, height: int = 240, color=(40, 160, 60),
                        quality: int = 70) -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


def generate_malformed_truncated_with_eoi() -> bytes:
    """The exact P6-R07 malformed reproducer (truncated entropy + re-appended EOI)."""
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (320, 240), (40, 160, 60)).save(buf, format="JPEG", quality=75)
    b = buf.getvalue()
    out = b[: len(b) // 2] + b"\xff\xd9"
    assert len(out) == MALFORMED_TRUNCATED_WITH_EOI_LENGTH
    assert hashlib.sha256(out).hexdigest() == MALFORMED_TRUNCATED_WITH_EOI_SHA256
    return out


def pad_jpeg_with_com(base: bytes, target: int) -> bytes:
    """Deterministically pad a valid JPEG to exactly `target` bytes via COM segments."""
    if target < len(base):
        raise ValueError("target smaller than base")
    need = target - len(base)
    parts = [base[:2]]
    while need > 0:
        consume = min(need, 65537)
        if 0 < consume < 4:
            raise ValueError(f"cannot pad with {consume} bytes (min COM is 4)")
        payload = consume - 4
        parts.append(b"\xff\xfe" + struct.pack(">H", payload + 2) + b"A" * payload)
        need -= consume
    parts.append(base[2:])
    out = b"".join(parts)
    assert len(out) == target
    return out


def make_upload_envelope(payload: bytes, *, version: str, capture_id: str = "cap-1",
                         node_id: str = "cam-1", boot_id: str = "cb1",
                         session_id: str = "cs1", binding_revision: int = 1,
                         media_type: str = "image/jpeg",
                         byte_length=None, bytes_sha256=None,
                         sequence: int = 3) -> str:
    template = pytest_fixture_positive(version)["image_upload"]
    msg = copy.deepcopy(template)
    msg["session_id"] = session_id
    c = msg["content"]
    c["node_id"] = node_id
    c["boot_id"] = boot_id
    c["binding_revision"] = binding_revision
    c["sequence"] = sequence
    b = c["body"]
    b["capture_id"] = capture_id
    b["media_type"] = media_type
    b["byte_length"] = len(payload) if byte_length is None else byte_length
    b["bytes_sha256"] = hashlib.sha256(payload).hexdigest() if bytes_sha256 is None else bytes_sha256
    msg["sha256"] = hashlib.sha256(rfc8785.dumps(c)).hexdigest()
    return json.dumps(msg, ensure_ascii=False)


def make_trusted_context(*, node_id="cam-1", boot_id="cb1", binding_revision=1,
                         session_id="cs1", capture_id="cap-1", expires_at=None,
                         deployment=DEPLOYMENT,
                         authority_source=ADM.FIXTURE_CAPTURE_AUTHORITY_SOURCE):
    return ADM.TrustedPrincipalContext(
        deployment=deployment,
        node_id=node_id,
        boot_id=boot_id,
        binding_revision=binding_revision,
        session_id=session_id,
        authority_source=authority_source,
        capture_id=capture_id,
        expires_at=expires_at,
    )


def make_scope(*, tenant_id="tenant-a", farm_id="farm-1", plot_id="plot-1", crop="cucumber"):
    return ADM.ResourceScope(tenant_id=tenant_id, farm_id=farm_id, plot_id=plot_id, crop=crop)


def make_lease(*, lease_id="lease-1", job_id="job-1", active=True, revoked=False,
               expires_at=LEASE_EXPIRES):
    return ADM.LeaseState(lease_id=lease_id, job_id=job_id, active=active,
                          revoked=revoked, expires_at=expires_at)


def make_binding(*, capture_id="cap-1", scope=None, job_id="job-1", lease_id="lease-1",
                 expires_at=None):
    scope = scope or make_scope()
    return ADM.CaptureBinding(
        capture_id=capture_id,
        resource_scope=scope.as_tuple(),
        job_id=job_id,
        lease_id=lease_id,
        expires_at=expires_at,
    )


def default_authority() -> ADM.OwnerCaptureAuthorityFixture:
    """Fresh lane-local owner authority fixture matching the standard records."""
    return ADM.default_fixture_authority()


def make_admission(*, version: str = F01.PROTOCOL_VERSION_V2, capture_id: str = "cap-1",
                   node_id: str = "cam-1", boot_id: str = "cb1", binding_revision: int = 1,
                   session_id: str = "cs1", tenant_id: str = "tenant-a",
                   farm_id: str = "farm-1", plot_id: str = "plot-1", crop: str = "cucumber",
                   job_id: str = "job-1", lease_id: str = "lease-1", lease_active: bool = True,
                   lease_revoked: bool = False, lease_expires_at: str = LEASE_EXPIRES,
                   capture_expires_at: str = CAPTURE_EXPIRES,
                   authorization_expires_at: str = AUTH_EXPIRES,
                   image_contract_version: str = None,
                   context_expires_at: str = None,
                   deployment=DEPLOYMENT,
                   expected_job_id: str = None,
                   authority_source=ADM.FIXTURE_CAPTURE_AUTHORITY_SOURCE,
                   binding="DEFAULT", binding_capture_id=None, binding_scope=None,
                   binding_job_id=None, binding_lease_id=None, binding_expires_at=None):
    context = make_trusted_context(
        node_id=node_id, boot_id=boot_id, binding_revision=binding_revision,
        session_id=session_id, capture_id=capture_id, expires_at=context_expires_at,
        deployment=deployment, authority_source=authority_source,
    )
    scope = make_scope(tenant_id=tenant_id, farm_id=farm_id, plot_id=plot_id, crop=crop)
    if binding == "DEFAULT":
        binding = make_binding(
            capture_id=capture_id if binding_capture_id is None else binding_capture_id,
            scope=scope if binding_scope is None else binding_scope,
            job_id=job_id if binding_job_id is None else binding_job_id,
            lease_id=lease_id if binding_lease_id is None else binding_lease_id,
            expires_at=binding_expires_at,
        )
    return ADM.TrustedCaptureAdmission(
        context=context,
        scope=scope,
        capture_id=capture_id,
        expected_job_id=job_id if expected_job_id is None else expected_job_id,
        lease=make_lease(lease_id=lease_id, job_id=job_id, active=lease_active,
                         revoked=lease_revoked, expires_at=lease_expires_at),
        capture_expires_at=capture_expires_at,
        authorization_expires_at=authorization_expires_at,
        protocol_version=version,
        image_contract_version=image_contract_version or version,
        binding=binding,
    )


def make_clock(utc_now: str = NOW_UTC) -> ADM.TrustedClock:
    return ADM.TrustedClock(utc_now=utc_now)


def make_manual_clock(utc_now: str = NOW_UTC) -> ADM.ManualClock:
    return ADM.ManualClock(utc_now)


def make_service(tmp_path: Path, *, clock=None, authority="DEFAULT", **kwargs):
    root = tmp_path / "p6store"
    tmp_path.mkdir(mode=0o700, parents=True, exist_ok=True)
    root.mkdir(mode=0o700, exist_ok=True)
    os.chmod(root, 0o700)
    bytes_store = STORE.ProtectedByteStore(root)
    receipts = STORE.ReceiptStore(root)
    service = SVC.P6UploadIngestionService(
        byte_store=bytes_store, receipt_store=receipts,
        clock=clock or make_clock(),
        authority=default_authority() if authority == "DEFAULT" else authority,
        **kwargs,
    )
    return service, bytes_store, receipts, root
