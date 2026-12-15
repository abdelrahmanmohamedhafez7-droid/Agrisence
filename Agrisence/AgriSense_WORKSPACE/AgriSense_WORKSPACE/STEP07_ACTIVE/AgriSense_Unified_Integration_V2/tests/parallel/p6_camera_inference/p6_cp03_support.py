"""P6 CP03 (Directive 04) shared test support for the inference worker.

FIXTURE PROVENANCE
------------------
* JPEGs come from `p6_cp02_support.generate_valid_jpeg` — GENERATED
  DETERMINISTIC_TEST_INPUT, not physical camera captures.
* `FixturePredictor` is a SYNTHETIC_FIXTURE_CONTROL double. It declares
  `execution_class = SYNTHETIC_FIXTURE_CONTROL` and can NEVER be counted as a
  real-model success: the label is copied into the persisted result provenance.
* Admission contexts and the owner authority fixture are the lane-local
  `P6_FIXTURE_CAPTURE_AUTHORITY_NOT_DEPLOYED_G01_G02` fixture values.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import p6_cp02_support as SUP  # noqa: E402

from scripts.parallel.p6_camera_inference import p6_inference_worker as W  # noqa: E402

BACKEND = SUP.BACKEND
F01 = SUP.F01
STORE = SUP.STORE
ADM = SUP.ADM
SVC = SUP.SVC
NOW_UTC = SUP.NOW_UTC
V2 = F01.PROTOCOL_VERSION_V2


def make_clock(utc_now: str = NOW_UTC):
    return SUP.make_clock(utc_now)


def make_manual_clock(utc_now: str = NOW_UTC):
    return SUP.make_manual_clock(utc_now)


def make_admission(**kwargs):
    return SUP.make_admission(**kwargs)


def default_authority():
    return SUP.default_authority()


def generate_valid_jpeg(**kwargs) -> bytes:
    return SUP.generate_valid_jpeg(**kwargs)


def make_upload_envelope(payload: bytes, **kwargs) -> str:
    return SUP.make_upload_envelope(payload, version=kwargs.pop("version", V2), **kwargs)


class _ListClock:
    """Trusted clock whose instants can be set explicitly (deterministic)."""

    def __init__(self, utc_now: str = NOW_UTC):
        self._moment = W.parse_utc(utc_now)

    def set(self, utc_now: str) -> None:
        self._moment = W.parse_utc(utc_now)

    def now(self):
        return self._moment


def cucumber_prediction(**overrides) -> dict:
    base = {
        "crop_type": "cucumber",
        "predicted_class": "Healthy",
        "raw_predicted_class": "Healthy",
        "rule_label": "healthy",
        "confidence": 0.9,
        "status": "classified",
        "raw_status": "accepted",
        "model_version": "cucumber-model-v1.0.0",
        "model_registry_key": "v1",
        "model_release_status": "development_only_external_validation_pending",
    }
    base.update(overrides)
    return base


def tomato_prediction(**overrides) -> dict:
    base = {
        "crop_type": "tomato",
        "predicted_class": "Tomato___healthy",
        "raw_predicted_class": "Tomato___healthy",
        "rule_label": "healthy",
        "confidence": 0.8,
        "status": "classified",
        "raw_status": "accepted",
        "model_version": "tomato-model-v1.0.0-integration",
        "model_registry_key": "v1",
        "model_release_status": "validation_blocked_development_only",
    }
    base.update(overrides)
    return base


def prediction_for_crop(crop: str, **overrides) -> dict:
    if crop == "cucumber":
        return cucumber_prediction(**overrides)
    return tomato_prediction(**overrides)


class FixturePredictor:
    """SYNTHETIC_FIXTURE_CONTROL predictor (never a real-model success)."""

    name = "FixturePredictor"
    execution_class = W.EXECUTION_CLASS_FIXTURE

    def __init__(self, prediction=None, *, crop="cucumber", error=None, calls=None):
        self._crop = crop
        self._prediction = prediction
        self._error = error
        self.calls = calls if calls is not None else []

    def predict(self, *, crop, raw_bytes):
        self.calls.append({"crop": crop, "byte_length": len(raw_bytes)})
        if self._error is not None:
            raise self._error
        prediction = self._prediction
        if prediction is None:
            prediction = prediction_for_crop(crop)
        return W.PredictorOutput(prediction=dict(prediction), decode={"format": "JPEG"})


class TamperingPredictor(FixturePredictor):
    """Returns a mutated prediction dict to prove the worker copies it verbatim."""

    name = "TamperingPredictor"

    def __init__(self, prediction, **kwargs):
        super().__init__(prediction, **kwargs)


# --------------------------------------------------------------------------- #
# Directive 05 (P6-R11) — owner inference-grant helpers (lane-local fixture)
# --------------------------------------------------------------------------- #
def grant_for_receipt(
    receipt,
    *,
    operation: str = ADM.GRANT_OPERATION_INFER,
    grant_id=None,
    expires_at_utc=None,
    model_version=None,
    status: str = "active",
    revoked: bool = False,
    **field_overrides,
):
    """Build an owner `InferenceGrant` bound to a committed durable receipt."""
    crop = receipt.scope[3]
    mv = model_version if model_version is not None else ADM.REGISTRY_ACTIVE_VERSIONS[crop]
    job_id, _ = W.deterministic_job_id(receipt, mv)
    default_grant_id = "grant-" + operation + "-" + job_id[len(W.JOB_ID_PREFIX):][:12]
    fields = dict(
        grant_id=grant_id or default_grant_id,
        scope=ADM.ResourceScope(
            tenant_id=receipt.scope[0], farm_id=receipt.scope[1],
            plot_id=receipt.scope[2], crop=crop,
        ),
        capture_id=receipt.capture_id,
        capture_job_id=receipt.job_id,
        receipt_id=receipt.receipt_id,
        protected_object_key=receipt.storage_object_key,
        crop=crop,
        model_version=mv,
        inference_job_id=job_id,
        authorized_operation=operation,
        status=status,
        revoked=revoked,
        expires_at_utc=expires_at_utc,
        bytes_sha256=receipt.bytes_sha256,
        byte_length=receipt.byte_length,
    )
    fields.update(field_overrides)
    return ADM.InferenceGrant(**fields)


def inference_authority_with(*grants):
    """Owner inference-grant authority fixture holding exactly `grants`."""
    return ADM.OwnerInferenceGrantAuthorityFixture(
        grants={g.grant_id: g for g in grants}
    )


def explicit_grant_id(authority, inference_job_id, *, operation):
    """Return a fixture's grant reference for a caller to pass explicitly."""
    if not isinstance(authority, ADM.OwnerInferenceGrantAuthorityFixture):
        return None
    grant = authority.find_grant_for_job(inference_job_id, operation=operation)
    return grant.grant_id if grant is not None else None


def default_inference_authority(receipt, *, expires_at_utc=None, include_read_result=True):
    """Lane-local owner inference authority granting `infer` (and `read_result`)."""
    grants = [grant_for_receipt(receipt, operation=ADM.GRANT_OPERATION_INFER,
                                expires_at_utc=expires_at_utc)]
    if include_read_result:
        grants.append(grant_for_receipt(receipt, operation=ADM.GRANT_OPERATION_READ_RESULT,
                                        expires_at_utc=expires_at_utc))
    return inference_authority_with(*grants)


def make_worker(service, bs, rs, js, clock, *, authority, inference_authority,
                predictor=None, approved=False, **kwargs):
    """Build a CP03 worker in the explicit execution mode for tests.

    `approved=True` uses the approved model predictor path (real execution).
    Otherwise the explicit SYNTHETIC test boundary is opted into.
    """
    if approved:
        return W.P6InferenceWorker(
            byte_store=bs, receipt_store=rs, job_store=js, clock=clock,
            authority=authority, inference_authority=inference_authority,
            predictor=predictor if predictor is not None else W.ApprovedModelPredictor(),
            service=service, **kwargs,
        )
    return W.P6InferenceWorker(
        byte_store=bs, receipt_store=rs, job_store=js, clock=clock,
        authority=authority, inference_authority=inference_authority,
        predictor=predictor if predictor is not None else FixturePredictor(),
        service=service, execution_mode=W.EXECUTION_MODE_SYNTHETIC,
        permit_synthetic_fixture=True, **kwargs,
    )


def make_store(tmp_path: Path, *, clock=None, authority="DEFAULT"):
    """Ingest-capable CP02 service + CP03 job store in `tmp_path`."""
    service, bs, rs, root = SUP.make_service(tmp_path, clock=clock)
    jobs_root = tmp_path / "p6jobs"
    jobs_root.mkdir(mode=0o700, exist_ok=True)
    os.chmod(jobs_root, 0o700)
    job_store = W.InferenceJobStore(jobs_root)
    return service, bs, rs, job_store, root



def make_tomato_authority(*, capture_id: str = "cap-tomato-1", job_id: str = "job-tomato-1",
                          lease_id: str = "lease-tomato-1"):
    """Lane-local owner authority fixture whose capture record is tomato-scoped.

    Mirrors `ADM.default_fixture_authority()` but with a tomato ResourceScope so
    the CP03 worker can be exercised for the tomato crop without touching the
    shared default fixture.
    """
    scope = ADM.ResourceScope(
        tenant_id="tenant-a", farm_id="farm-1", plot_id="plot-1", crop="tomato"
    )
    return ADM.OwnerCaptureAuthorityFixture(
        authority_id=ADM.FIXTURE_CAPTURE_AUTHORITY_SOURCE,
        deployments=(F01.Deployment("simulation", "lab-sim"),),
        enrollments={
            ("cam-1", "cb1", 1): ADM.DeviceEnrollment("cam-1", "cb1", 1, active=True, revoked=False),
        },
        captures={
            capture_id: ADM.CaptureRecord(
                capture_id=capture_id,
                scope=scope,
                job_id=job_id,
                lease_id=lease_id,
                capture_expires_at=SUP.CAPTURE_EXPIRES,
                authorization_expires_at=SUP.AUTH_EXPIRES,
            ),
        },
        leases={
            lease_id: ADM.LeaseRecord(
                lease_id=lease_id, job_id=job_id, capture_id=capture_id,
                active=True, revoked=False, expires_at=SUP.LEASE_EXPIRES,
            ),
        },
    )


def make_tomato_admission(*, capture_id: str = "cap-tomato-1", job_id: str = "job-tomato-1",
                          lease_id: str = "lease-tomato-1"):
    return SUP.make_admission(
        capture_id=capture_id, crop="tomato", job_id=job_id, lease_id=lease_id,
        expected_job_id=job_id,
    )

def ingest_valid(service, *, raw: bytes | None = None, admission=None, **admission_kwargs):
    admission = admission or make_admission(**admission_kwargs)
    payload = raw if raw is not None else generate_valid_jpeg()
    envelope = make_upload_envelope(
        payload, version=admission.protocol_version,
        capture_id=admission.capture_id, node_id=admission.context.node_id,
        boot_id=admission.context.boot_id, session_id=admission.context.session_id,
        binding_revision=admission.context.binding_revision,
    )
    result = service.ingest(envelope, payload, admission=admission)
    return admission, payload, result
