"""P6 CP04 (Directive 05 Part B) — isolated camera capture->inference lifecycle.

SCOPE AND HONEST LIMITS (read this first)
-----------------------------------------
This module is the **lane-local isolated CP04 candidate** for a reusable
camera lifecycle built on the existing CP02 ingestion and CP03 worker modules.
It is NOT deployed production code, NOT an integrated G03 acceptance, and it
does NOT schedule, poll, open sockets, drive GPIO, talk to Flutter/GUI, expose
Swagger or touch any device. It adds NO competing scheduler, NO competing API,
NO competing transport and NO competing storage: it only composes the already
accepted CP01/CP02/CP03 seams over owner-provided fixture job interfaces.

WHAT ONE LIFECYCLE RUN DOES
---------------------------
A bounded orchestration seam (``run_once`` / ``drain`` / ``poll_due``) with
owner-provided job records (``CameraJobRecord``) performs, per job:

1. **capture request** — builds the F01 ``capture_request`` (down) message and
   validates it against the trusted owner context; the request carries an
   explicit UTC expiry. It is a record only (no message is sent anywhere).
2. **capture status** — consumes the F01 ``capture_status`` (up) claim,
   validates + correlates it to the request (same capture id, same target
   binding), and classifies the claimed status (capturing / captured / failed /
   unknown).
3. **upload** — builds the F01 ``image_upload`` (up) claim and ingests the
   payload through the CP02 operational service (real JPEG validation,
   protected storage, durable receipt). The ``image_receipt`` (down) claim is
   correlated against the upload. Duplicate/replayed uploads are idempotent.
4. **inference job** — registers a SEPARATE deterministic inference job via
   the CP03 worker (owner inference grant required) and consumes the persisted
   job row — the independent consumer process is given ONLY the job id and
   re-reads the durable job/receipt/bytes from the trusted stores
   (``process_persisted_job``), never re-supplied an untrusted handoff.
5. **terminal result + protected retrieval** — the persisted terminal result is
   read through the owner-authorized CP03 read seam
   (``read_terminal_result`` with an explicit ``read_result`` grant id).

LIFECYCLE DISTINCTIONS (never collapsed)
----------------------------------------
* ``captured != stored``: a ``captured`` status claim is not a durable receipt;
  ``durable_receipt`` is set ONLY after the committed CP02 transaction.
* ``uploaded != inferred``: a durable receipt is not an inference result; the
  job/result state is tracked separately and inference never runs inside
  upload.
* ``unavailable != healthy``: an unavailable model/runtime is recorded as
  ``UNAVAILABLE_OR_DEGRADED`` and is never reported as captured/healthy.
* ``timeout fabricates nothing``: a capture/status timeout (or an absent,
  malformed, expired or conflicting claim) records an explicit non-success
  state with a machine code and NEVER invents a capture, a receipt, a
  prediction or a success.

RESTART-SAFE CORRELATION / DEDUP
--------------------------------
All lifecycle state is derived from durable stores (CP02 ReceiptStore +
CP03 InferenceJobStore) and a lifecycle record bound to the durable receipt
identity. A capture id resolves to at most one durable receipt (CP02 conflict
rules); a receipt resolves to at most one deterministic inference job; a
replayed orchestration run observes the existing receipt/job/result and does
not create duplicates.

EVIDENCE TIER
-------------
ACTUAL_ISOLATED_IMPLEMENTATION. Fixtures are GENERATED_DETERMINISTIC_TEST_INPUT
deterministic JPEGs and SYNTHETIC_FIXTURE_CONTROL predictors unless the
qualified runtime executes the approved model path. Owner-controlled fixtures
are lane-local (``P6_FIXTURE_*_NOT_DEPLOYED_*``), never deployed G01/G02/G03.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from iot import f01_contracts as F01

from scripts.parallel.p6_camera_inference import p6_capture_admission as ADM
from scripts.parallel.p6_camera_inference import p6_contract_seam as SEAM
from scripts.parallel.p6_camera_inference import p6_inference_worker as W
from scripts.parallel.p6_camera_inference import p6_jpeg_validator as JPEG
from scripts.parallel.p6_camera_inference import p6_protected_storage as STORE
from scripts.parallel.p6_camera_inference import p6_upload_service as SVC
from scripts.parallel.p6_camera_inference import p6_cp04_events as EV
from scripts.parallel.p6_camera_inference import (
    p6_p7_event_proposal as P7EVENT,
)

LIFECYCLE_VERSION = "p6-cp04-camera-lifecycle/1.0"
LIFECYCLE_STATUS = "ISOLATED_IMPLEMENTATION_NOT_DEPLOYED_G03"

#: Capture trigger kinds (scheduled vs on-demand); both use the same seam.
TRIGGER_SCHEDULED = "scheduled"
TRIGGER_ON_DEMAND = "on_demand"
TRIGGER_KINDS: Tuple[str, ...] = (TRIGGER_SCHEDULED, TRIGGER_ON_DEMAND)

#: Terminal/non-terminal lifecycle states (never collapsed).
ST_REQUESTED = "CAPTURE_REQUESTED"
ST_CAPTURING = "CAPTURE_IN_PROGRESS"
ST_CAPTURE_FAILED = "CAPTURE_FAILED"
ST_CAPTURE_DEGRADED = "CAMERA_DEGRADED"
ST_CAPTURE_TIMEOUT = "CAPTURE_STATUS_TIMEOUT"
ST_CAPTURE_EXPIRED = "CAPTURE_REQUEST_EXPIRED"
ST_CAPTURED = "CAPTURED_NOT_STORED"
ST_UPLOAD_REJECTED = "UPLOAD_REJECTED"
ST_STORED = "DURABLE_RECEIPT_STORED"
ST_INFERENCE_PENDING = "INFERENCE_JOB_REGISTERED"
ST_INFERENCE_DONE = "INFERENCE_TERMINAL_RESULT_PERSISTED"
ST_INFERENCE_INCONCLUSIVE = "INFERENCE_TERMINAL_INCONCLUSIVE"
ST_INFERENCE_UNAVAILABLE = "INFERENCE_UNAVAILABLE_OR_DEGRADED"
ST_INFERENCE_FAILED = "INFERENCE_TERMINAL_FAILURE"

LIFECYCLE_STATES: Tuple[str, ...] = (
    ST_REQUESTED, ST_CAPTURING, ST_CAPTURE_FAILED, ST_CAPTURE_DEGRADED,
    ST_CAPTURE_TIMEOUT, ST_CAPTURE_EXPIRED, ST_CAPTURED, ST_UPLOAD_REJECTED,
    ST_STORED, ST_INFERENCE_PENDING, ST_INFERENCE_DONE,
    ST_INFERENCE_INCONCLUSIVE, ST_INFERENCE_UNAVAILABLE, ST_INFERENCE_FAILED,
)
TERMINAL_LIFECYCLE_STATES: Tuple[str, ...] = (
    ST_CAPTURE_FAILED, ST_CAPTURE_DEGRADED, ST_CAPTURE_TIMEOUT,
    ST_CAPTURE_EXPIRED, ST_UPLOAD_REJECTED, ST_INFERENCE_DONE,
    ST_INFERENCE_INCONCLUSIVE, ST_INFERENCE_UNAVAILABLE, ST_INFERENCE_FAILED,
)


def _utc_now(clock) -> str:
    return W._utc_iso(clock.now())


# --------------------------------------------------------------------------- #
# F01 message builders (claim tier only; nothing is transmitted)
# --------------------------------------------------------------------------- #
def build_capture_request(
    *,
    protocol_version: str,
    deployment: F01.Deployment,
    node_id: str,
    boot_id: str,
    binding_revision: int,
    session_id: str,
    capture_id: str,
    expires_at: str,
    sequence: int,
    sent_at: str,
    event_id: Optional[str] = None,
) -> str:
    """Build an F01 ``capture_request`` (down) envelope (claim only)."""
    content = {
        "protocol_version": protocol_version,
        "mode": deployment.mode,
        "environment": deployment.environment,
        "node_id": node_id,
        "boot_id": boot_id,
        "direction": "down",
        "stream": "capture_request",
        "sequence": sequence,
        "event_id": event_id or f"evt-{node_id}-capture_request-{sequence}",
        "kind": "capture_request",
        "binding_revision": binding_revision,
        "sent_at": sent_at,
        "body": {"capture_id": capture_id, "expires_at": expires_at},
    }
    digest = hashlib.sha256(W.canonical_bytes(content)).hexdigest()
    return json.dumps({"session_id": session_id, "content": content, "sha256": digest},
                      ensure_ascii=False)


def build_capture_status(
    *,
    protocol_version: str,
    deployment: F01.Deployment,
    node_id: str,
    boot_id: str,
    binding_revision: int,
    session_id: str,
    capture_id: str,
    status: str,
    sequence: int,
    sent_at: str,
    event_id: Optional[str] = None,
) -> str:
    if status not in ("capturing", "captured", "failed", "unknown"):
        raise ValueError(f"unsupported capture_status {status!r}")
    content = {
        "protocol_version": protocol_version,
        "mode": deployment.mode,
        "environment": deployment.environment,
        "node_id": node_id,
        "boot_id": boot_id,
        "direction": "up",
        "stream": "capture_status",
        "sequence": sequence,
        "event_id": event_id or f"evt-{node_id}-capture_status-{sequence}",
        "kind": "capture_status",
        "binding_revision": binding_revision,
        "sent_at": sent_at,
        "body": {"capture_id": capture_id, "status": status},
    }
    digest = hashlib.sha256(W.canonical_bytes(content)).hexdigest()
    return json.dumps({"session_id": session_id, "content": content, "sha256": digest},
                      ensure_ascii=False)


def build_image_upload(
    *,
    protocol_version: str,
    deployment: F01.Deployment,
    node_id: str,
    boot_id: str,
    binding_revision: int,
    session_id: str,
    capture_id: str,
    payload: bytes,
    media_type: str = "image/jpeg",
    sequence: int,
    sent_at: str,
    event_id: Optional[str] = None,
) -> str:
    content = {
        "protocol_version": protocol_version,
        "mode": deployment.mode,
        "environment": deployment.environment,
        "node_id": node_id,
        "boot_id": boot_id,
        "direction": "up",
        "stream": "image_upload",
        "sequence": sequence,
        "event_id": event_id or f"evt-{node_id}-image_upload-{sequence}",
        "kind": "image_upload",
        "binding_revision": binding_revision,
        "sent_at": sent_at,
        "body": {
            "capture_id": capture_id,
            "media_type": media_type,
            "byte_length": len(payload),
            "bytes_sha256": hashlib.sha256(payload).hexdigest(),
        },
    }
    digest = hashlib.sha256(W.canonical_bytes(content)).hexdigest()
    return json.dumps({"session_id": session_id, "content": content, "sha256": digest},
                      ensure_ascii=False)


def build_image_receipt(
    *,
    receipt,
    protocol_version: str,
    deployment: F01.Deployment,
    node_id: str,
    boot_id: str,
    binding_revision: int,
    session_id: str,
    sequence: int,
    sent_at: str,
    event_id: Optional[str] = None,
) -> str:
    """Build the F01 ``image_receipt`` (down) claim from a committed receipt."""
    content = {
        "protocol_version": protocol_version,
        "mode": deployment.mode,
        "environment": deployment.environment,
        "node_id": node_id,
        "boot_id": boot_id,
        "direction": "down",
        "stream": "image_receipt",
        "sequence": sequence,
        "event_id": event_id or f"evt-{node_id}-image_receipt-{sequence}",
        "kind": "image_receipt",
        "binding_revision": binding_revision,
        "sent_at": sent_at,
        "body": {
            "capture_id": receipt.capture_id,
            "receipt_id": receipt.receipt_id,
            "media_type": receipt.media_type,
            "byte_length": receipt.byte_length,
            "bytes_sha256": receipt.bytes_sha256,
            "status": "durable",
        },
    }
    digest = hashlib.sha256(W.canonical_bytes(content)).hexdigest()
    return json.dumps({"session_id": session_id, "content": content, "sha256": digest},
                      ensure_ascii=False)


# --------------------------------------------------------------------------- #
# Owner-provided job records + G02 fixture job interface (lane-local)
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class CameraJobRecord:
    """One owner-provided camera lifecycle job record (G02 fixture interface).

    All fields are owner-supplied trusted context; NONE comes from a wire
    message. ``trigger`` distinguishes scheduled from on-demand captures; both
    execute the same bounded seam.
    """

    job_id: str
    trigger: str                       # scheduled | on_demand
    scope: ADM.ResourceScope
    capture_id: str
    capture_job_id: str
    lease_id: str
    node_id: str
    boot_id: str
    binding_revision: int
    session_id: str
    protocol_version: str
    due_at_utc: Optional[str] = None   # scheduled trigger instant (owner UTC)
    capture_expires_at: str = "2026-12-14T12:10:00Z"
    authorization_expires_at: str = "2026-12-14T13:00:00Z"
    lease_expires_at: str = "2026-12-14T12:30:00Z"
    grant_expires_at_utc: Optional[str] = None


class OwnerCameraFixtureInterface:
    """Owner-provided G02-style fixture job source (lane-local, NOT G02).

    Supplies pending capture jobs and the owner capture authority records. A
    real deployment replaces this with the canonical G02 camera-job API; this
    lane never invents a competing job scheduler or transport.
    """

    PROPOSAL_VERSION = "p6-camera-job-fixture-proposal/1.0"
    SOURCE = "P6_FIXTURE_CAMERA_JOB_INTERFACE_NOT_DEPLOYED_G02_G03"

    def __init__(self, *, jobs: Sequence[CameraJobRecord] = (),
                 deployment: Optional[F01.Deployment] = None):
        self.jobs: List[CameraJobRecord] = list(jobs)
        self.deployment = deployment or F01.Deployment("simulation", "lab-sim")

    def pending_jobs(self) -> List[CameraJobRecord]:
        return list(self.jobs)

    def due_jobs(self, now_utc: str) -> List[CameraJobRecord]:
        """Scheduled jobs whose owner UTC ``due_at_utc`` has arrived (and
        on-demand jobs, which are always due)."""
        now = W.parse_utc(now_utc) if isinstance(now_utc, str) and now_utc.endswith("Z") else None
        out: List[CameraJobRecord] = []
        for rec in self.jobs:
            if rec.trigger == TRIGGER_ON_DEMAND:
                out.append(rec)
            elif rec.trigger == TRIGGER_SCHEDULED:
                if rec.due_at_utc is None or now is None:
                    continue
                if W.parse_utc(rec.due_at_utc) <= now:
                    out.append(rec)
        return out

    def add_job(self, record: CameraJobRecord) -> None:
        if record.trigger not in TRIGGER_KINDS:
            raise ValueError(f"unsupported trigger {record.trigger!r}")
        self.jobs.append(record)

    def capture_authority(self, record: CameraJobRecord) -> ADM.OwnerCaptureAuthorityFixture:
        """Owner capture-authority fixture bound to exactly this job record."""
        return build_capture_authority_for(record)

    def admission(self, record: CameraJobRecord) -> ADM.TrustedCaptureAdmission:
        return build_admission_for(record)


def build_capture_authority_for(record: CameraJobRecord) -> ADM.OwnerCaptureAuthorityFixture:
    return ADM.OwnerCaptureAuthorityFixture(
        authority_id=ADM.FIXTURE_CAPTURE_AUTHORITY_SOURCE,
        deployments=(F01.Deployment("simulation", "lab-sim"),),
        enrollments={
            (record.node_id, record.boot_id, record.binding_revision): ADM.DeviceEnrollment(
                record.node_id, record.boot_id, record.binding_revision,
                active=True, revoked=False,
            ),
        },
        captures={
            record.capture_id: ADM.CaptureRecord(
                capture_id=record.capture_id, scope=record.scope,
                job_id=record.capture_job_id, lease_id=record.lease_id,
                capture_expires_at=record.capture_expires_at,
                authorization_expires_at=record.authorization_expires_at,
            ),
        },
        leases={
            record.lease_id: ADM.LeaseRecord(
                lease_id=record.lease_id, job_id=record.capture_job_id,
                capture_id=record.capture_id, active=True, revoked=False,
                expires_at=record.lease_expires_at,
            ),
        },
    )


def build_admission_for(record: CameraJobRecord) -> ADM.TrustedCaptureAdmission:
    context = ADM.TrustedPrincipalContext(
        deployment=F01.Deployment("simulation", "lab-sim"),
        node_id=record.node_id, boot_id=record.boot_id,
        binding_revision=record.binding_revision, session_id=record.session_id,
        authority_source=ADM.FIXTURE_CAPTURE_AUTHORITY_SOURCE,
        capture_id=record.capture_id,
    )
    return ADM.TrustedCaptureAdmission(
        context=context,
        scope=record.scope,
        capture_id=record.capture_id,
        expected_job_id=record.capture_job_id,
        lease=ADM.LeaseState(
            lease_id=record.lease_id, job_id=record.capture_job_id, active=True,
            revoked=False, expires_at=record.lease_expires_at,
        ),
        capture_expires_at=record.capture_expires_at,
        authorization_expires_at=record.authorization_expires_at,
        protocol_version=record.protocol_version,
        image_contract_version=record.protocol_version,
        binding=ADM.CaptureBinding(
            capture_id=record.capture_id, resource_scope=record.scope.as_tuple(),
            job_id=record.capture_job_id, lease_id=record.lease_id,
        ),
    )


# --------------------------------------------------------------------------- #
# Lifecycle state record (persisted identity is the durable receipt/job)
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class LifecycleRecord:
    """Serialisable lifecycle observation for one owner job record."""

    lifecycle_version: str
    status: str
    job_id: str
    trigger: str
    scope: Dict[str, str]
    capture_id: str
    capture_job_id: str
    # Distinct evidence markers — never collapsed.
    capture_requested: bool = False
    capture_status_claim: Optional[str] = None
    capture_status_verified: bool = False
    captured_claimed: bool = False
    captured_not_stored: bool = False
    durable_receipt: bool = False
    upload_rejected: bool = False
    uploaded_not_inferred: bool = False
    inference_job_id: Optional[str] = None
    inference_registered: bool = False
    inference_terminal: bool = False
    inference_state: Optional[str] = None
    inference_unavailable: bool = False
    # Legacy technical-outcome signal only: True means a SUCCEEDED inference
    # output was persisted; False means unavailable/terminal failure; None
    # means inconclusive or not yet classified. It NEVER describes plant
    # health or disease state (which lives only in the authorized prediction).
    inference_healthy: Optional[bool] = None
    result_readable: bool = False
    result_digest_ok: bool = False
    durable_receipt_id: Optional[str] = None
    upload_bytes_sha256: Optional[str] = None
    upload_byte_length: Optional[int] = None
    reason_code: str = ""
    detail: str = ""
    degraded: bool = False
    degradation_code: str = ""
    timeout: bool = False
    timeout_stage: str = ""
    yellow_led_eligible: bool = False
    yellow_led_claimed: bool = False
    ledger: Tuple[str, ...] = field(default_factory=tuple)

    def as_dict(self) -> Dict[str, object]:
        return {
            "lifecycle_version": self.lifecycle_version,
            "status": self.status,
            "job_id": self.job_id,
            "trigger": self.trigger,
            "scope": dict(self.scope),
            "capture_id": self.capture_id,
            "capture_job_id": self.capture_job_id,
            "capture_requested": self.capture_requested,
            "capture_status_claim": self.capture_status_claim,
            "capture_status_verified": self.capture_status_verified,
            "captured_claimed": self.captured_claimed,
            "captured_not_stored": self.captured_not_stored,
            "durable_receipt": self.durable_receipt,
            "upload_rejected": self.upload_rejected,
            "uploaded_not_inferred": self.uploaded_not_inferred,
            "inference_job_id": self.inference_job_id,
            "inference_registered": self.inference_registered,
            "inference_terminal": self.inference_terminal,
            "inference_state": self.inference_state,
            "inference_unavailable": self.inference_unavailable,
            "inference_healthy": self.inference_healthy,
            "result_readable": self.result_readable,
            "result_digest_ok": self.result_digest_ok,
            "durable_receipt_id": self.durable_receipt_id,
            "upload_bytes_sha256": self.upload_bytes_sha256,
            "upload_byte_length": self.upload_byte_length,
            "reason_code": self.reason_code,
            "detail": self.detail,
            "degraded": self.degraded,
            "degradation_code": self.degradation_code,
            "timeout": self.timeout,
            "timeout_stage": self.timeout_stage,
            "yellow_led_eligible": self.yellow_led_eligible,
            "yellow_led_claimed": self.yellow_led_claimed,
            "ledger": list(self.ledger),
        }


# --------------------------------------------------------------------------- #
# Capture status / expiry classification (pure; never fabricates)
# --------------------------------------------------------------------------- #
def classify_capture_status(
    request_outcome, status_outcome, *, now_utc: str, request_expires_at: str,
    request_capture_id: str,
) -> Tuple[str, str, str, bool]:
    """Classify a capture-status claim against its validated request.

    Returns (lifecycle_state, reason_code, detail, terminal). Fail-closed:
    any missing/invalid/expired/conflicting claim yields an explicit
    non-success with NO captured/stored inference.
    """
    if request_outcome is None or request_outcome.status is not SEAM.OutcomeStatus.ACCEPTED:
        code = getattr(request_outcome, "reason_code", "CAPTURE_REQUEST_INVALID")
        return (ST_CAPTURE_FAILED, f"CAPTURE_REQUEST_INVALID: {code}",
                getattr(request_outcome, "detail", ""), True)
    now = W.parse_utc(now_utc)
    req_expires = W.parse_utc(request_expires_at)
    if status_outcome is None:
        if now >= req_expires:
            return (ST_CAPTURE_TIMEOUT, "CAPTURE_STATUS_TIMEOUT",
                    "no capture status received before the request expiry", True)
        return (ST_CAPTURE_TIMEOUT, "CAPTURE_STATUS_ABSENT",
                "no capture status claim was supplied", True)
    if status_outcome.status is not SEAM.OutcomeStatus.ACCEPTED:
        return (ST_CAPTURE_FAILED, f"CAPTURE_STATUS_INVALID: {status_outcome.reason_code}",
                status_outcome.detail, True)
    correlated = SEAM.correlate_capture_and_status(request_outcome, status_outcome)
    if correlated.status is not SEAM.OutcomeStatus.ACCEPTED:
        return (ST_CAPTURE_FAILED, f"CAPTURE_STATUS_CORRELATION_FAILED: {correlated.reason_code}",
                correlated.detail, True)
    claim = status_outcome.message.body.status
    if claim == "capturing":
        if now >= req_expires:
            return (ST_CAPTURE_TIMEOUT, "CAPTURE_STATUS_TIMEOUT",
                    "still capturing after the request expiry", True)
        return (ST_CAPTURING, "OK", "capture in progress", False)
    if claim == "captured":
        if now > req_expires:
            return (ST_CAPTURE_EXPIRED, "CAPTURE_STATUS_AFTER_EXPIRY",
                    "captured status claimed after the request expiry", True)
        return (ST_CAPTURED, "OK", "captured claim accepted (NOT stored)", False)
    if claim == "failed":
        return (ST_CAPTURE_FAILED, "CAPTURE_DEVICE_REPORTED_FAILURE",
                "device reported capture failure", True)
    # unknown / anything else -> never healthy
    return (ST_CAPTURE_DEGRADED, "CAPTURE_STATUS_UNKNOWN",
            "device reported unknown capture status", True)


# --------------------------------------------------------------------------- #
# Orchestration seam (bounded; run-once / drain / poll)
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class LifecycleRun:
    record: LifecycleRecord
    receipt: Optional[object] = None
    inference_run: Optional[object] = None
    result_payload: Optional[Dict[str, object]] = None


class CameraLifecycleOrchestrator:
    """Bounded capture->upload->inference->retrieval orchestration seam.

    Composes CP03's worker (+ CP02 service/stores). No background loop, no
    sockets, no device I/O, no GPIO. The caller owns the loop; ``run_once``
    processes one owner job record, ``drain`` processes the fixture's pending
    jobs, ``poll_due`` processes scheduled jobs whose due time has arrived.
    """

    PROTOCOL_VERSION = LIFECYCLE_VERSION

    def __init__(
        self,
        *,
        interface: OwnerCameraFixtureInterface,
        worker: W.P6InferenceWorker,
        service: SVC.P6UploadIngestionService,
        clock,
        inference_authority: ADM.OwnerInferenceGrantAuthorityFixture,
        payload_provider: Optional[Callable[[CameraJobRecord], bytes]] = None,
        status_provider: Optional[Callable[[CameraJobRecord], Optional[str]]] = None,
        enforce_cpu_policy: bool = False,
    ):
        if not isinstance(interface, OwnerCameraFixtureInterface):
            raise TypeError("interface must be an OwnerCameraFixtureInterface")
        if not isinstance(worker, W.P6InferenceWorker):
            raise TypeError("worker must be a P6InferenceWorker")
        if not isinstance(inference_authority, ADM.OwnerInferenceGrantAuthorityFixture):
            raise TypeError("inference_authority must be an OwnerInferenceGrantAuthorityFixture")
        self.interface = interface
        self.worker = worker
        self.service = service
        self.clock = clock
        self.inference_authority = inference_authority
        self._payload_provider = payload_provider
        self._status_provider = status_provider
        self.enforce_cpu_policy = bool(enforce_cpu_policy)
        # Restart-safe correlation cache keyed by capture_id: durable identity
        # is always re-read from the stores, never from this cache.
        self._seen: Dict[str, str] = {}

    # -- helpers ---------------------------------------------------------- #
    def _now_iso(self) -> str:
        return _utc_now(self.clock)

    def _payload_for(self, record: CameraJobRecord) -> bytes:
        if self._payload_provider is not None:
            return self._payload_provider(record)
        raise ValueError(
            "no payload provider: an owner-supplied capture payload is required"
        )

    def _status_for(self, record: CameraJobRecord) -> Optional[str]:
        # No status provider == absent claim (None), NOT a captured claim.
        # A provider is always callable; wrap it so a None return is distinct.
        if self._status_provider is not None:
            return self._status_provider(record)
        return None

    def _has_status_provider(self) -> bool:
        return self._status_provider is not None

    @staticmethod
    def _base_record(record: CameraJobRecord) -> Dict[str, object]:
        return {
            "lifecycle_version": LIFECYCLE_VERSION,
            "job_id": record.job_id,
            "trigger": record.trigger,
            "scope": {
                "tenant_id": record.scope.tenant_id, "farm_id": record.scope.farm_id,
                "plot_id": record.scope.plot_id, "crop": record.scope.crop,
            },
            "capture_id": record.capture_id,
            "capture_job_id": record.capture_job_id,
        }

    def _authority(self, record: CameraJobRecord) -> ADM.OwnerCaptureAuthorityFixture:
        return self.interface.capture_authority(record)

    def _admission(self, record: CameraJobRecord) -> ADM.TrustedCaptureAdmission:
        return self.interface.admission(record)

    def _grant_authority(self, record: CameraJobRecord) -> ADM.OwnerInferenceGrantAuthorityFixture:
        """Return the owner inference grant authority (caller-supplied)."""
        return self.inference_authority

    # -- the bounded seam ----------------------------------------------- #
    def run_once(
        self,
        record: CameraJobRecord,
        *,
        payload: Optional[bytes] = None,
        capture_status: Optional[str] = None,
        capture_status_sequence: int = 2,
        upload_sequence: int = 3,
        capture_request_sequence: int = 1,
        run_inference: bool = True,
        read_result: bool = True,
        read_grant_id: Optional[str] = None,
    ) -> LifecycleRun:
        """Run the full lifecycle for ONE owner job record (idempotent).

        Result retrieval is optional (`read_result`); when enabled, the caller
        supplies the exact owner read credential with `read_grant_id`. The
        worker never discovers a read grant from the deterministic job id.
        """
        ledger: List[str] = []

        def finish_clean(status: str, *, receipt=None, inference_run=None,
                         result_payload=None, **kw) -> LifecycleRun:
            kw.pop("_receipt", None); kw.pop("_inference_run", None)
            kw.pop("_result_payload", None)
            kw.setdefault("uploaded_not_inferred", True)
            base = self._base_record(record)
            base["status"] = status
            base["ledger"] = tuple(ledger)
            base.update(kw)
            return LifecycleRun(record=LifecycleRecord(**base), receipt=receipt,
                                inference_run=inference_run, result_payload=result_payload)

        def continue_from_receipt(receipt, handoff, stored_kwargs) -> LifecycleRun:
            """Register/consume inference from one already verified receipt.

            Both fresh uploads and restart recovery use this exact path. The
            receipt/job identity remains authoritative; readback is separately
            authorized and never inferred from worker success.
            """
            if not run_inference:
                return finish_clean(
                    ST_STORED, reason_code="OK",
                    detail="durable receipt verified; inference not requested in this run",
                    receipt=receipt, **stored_kwargs,
                )
            if not isinstance(handoff, dict):
                return finish_clean(
                    ST_STORED, reason_code="INFERENCE_HANDOFF_MISSING",
                    detail="no internal handoff is available for the verified receipt",
                    receipt=receipt, **stored_kwargs,
                )

            grant_authority = self._grant_authority(record)
            acc = self.worker.accept_handoff(
                handoff, admission=admission, authority=authority,
                inference_authority=grant_authority,
            )
            if not acc.accepted or acc.job is None:
                ledger.append(f"INFERENCE_REGISTRATION_REFUSED:{acc.reason_code}")
                return finish_clean(
                    ST_STORED, reason_code=f"INFERENCE_REGISTRATION_REFUSED: {acc.reason_code}",
                    detail=acc.detail, receipt=receipt, **stored_kwargs,
                )
            job_id = acc.job.job_id
            ledger.append("INFERENCE_JOB_REGISTERED")
            stored_kwargs.update(inference_job_id=job_id, inference_registered=True)
            self._seen[record.capture_id] = job_id

            # Consume only the persisted job. Upload/capture authorization is
            # deliberately not re-run on this path.
            run = self.worker.process_persisted_job(
                job_id, inference_authority=grant_authority,
            )
            ledger.append(f"INFERENCE_RUN:{run.outcome}")
            actual_state = run.state if run.outcome == "ALREADY_TERMINAL" else run.outcome
            result_payload = None
            result_readable = False
            result_digest_ok = False
            result_readback = None
            if read_result and run.job_id is not None:
                result_readback = self.worker.read_terminal_result(
                    job_id, grant_id=read_grant_id,
                )
                rb_payload = result_readback.payload
                rb_state_matches = (
                    result_readback.state == actual_state
                    and isinstance(rb_payload, dict)
                    and rb_payload.get("state") == actual_state
                )
                if (
                    result_readback.found and result_readback.authorized
                    and result_readback.digest_ok and rb_state_matches
                ):
                    result_payload = rb_payload
                    result_readable = True
                    result_digest_ok = True
                    ledger.append("RESULT_RETRIEVED:OK")
                else:
                    rb_code = result_readback.reason_code or result_readback.error or "UNKNOWN"
                    if result_readback.found and result_readback.digest_ok and not rb_state_matches:
                        rb_code = "RESULT_STATE_MISMATCH"
                    ledger.append("RESULT_RETRIEVAL:" + rb_code)

            readback_detail = ""
            if result_readback is not None and not result_readable:
                readback_detail = result_readback.error or result_readback.reason_code

            if run.outcome == "ALREADY_TERMINAL" and actual_state not in W.TERMINAL_STATES:
                return finish_clean(
                    ST_INFERENCE_FAILED, inference_terminal=True,
                    inference_state=actual_state, inference_healthy=False,
                    uploaded_not_inferred=False, reason_code="PERSISTED_TERMINAL_STATE_INVALID",
                    detail="worker reported ALREADY_TERMINAL with an unknown/nonterminal persisted state",
                    receipt=receipt, inference_run=run, result_payload=None,
                    **stored_kwargs,
                )
            if actual_state == W.STATE_SUCCEEDED:
                reason = (
                    result_readback.reason_code or result_readback.error
                    if result_readback is not None and not result_readable
                    else (run.reason_code or ("ALREADY_TERMINAL" if run.outcome == "ALREADY_TERMINAL" else "OK"))
                )
                return finish_clean(
                    ST_INFERENCE_DONE, inference_terminal=True,
                    inference_state=W.STATE_SUCCEEDED, inference_healthy=True,
                    result_readable=result_readable, result_digest_ok=result_digest_ok,
                    uploaded_not_inferred=False, reason_code=reason,
                    detail=readback_detail or run.detail,
                    receipt=receipt, inference_run=run, result_payload=result_payload,
                    **stored_kwargs,
                )
            if actual_state == W.STATE_INCONCLUSIVE:
                reason = (
                    result_readback.reason_code or result_readback.error
                    if result_readback is not None and not result_readable
                    else (run.reason_code or "INCONCLUSIVE_MODEL_ABSTENTION")
                )
                return finish_clean(
                    ST_INFERENCE_INCONCLUSIVE, inference_terminal=True,
                    inference_state=W.STATE_INCONCLUSIVE, inference_healthy=None,
                    result_readable=result_readable, result_digest_ok=result_digest_ok,
                    uploaded_not_inferred=False, reason_code=reason,
                    detail=readback_detail or run.detail,
                    receipt=receipt, inference_run=run, result_payload=result_payload,
                    **stored_kwargs,
                )
            if actual_state == W.STATE_UNAVAILABLE:
                return finish_clean(
                    ST_INFERENCE_UNAVAILABLE, inference_terminal=False,
                    inference_state=W.STATE_UNAVAILABLE, inference_unavailable=True,
                    inference_healthy=False, uploaded_not_inferred=True,
                    degraded=True, degradation_code=run.reason_code,
                    reason_code=run.reason_code, detail=run.detail,
                    receipt=receipt, inference_run=run, result_payload=None,
                    **stored_kwargs,
                )
            if actual_state == W.STATE_TERMINAL_FAILURE or run.outcome in ("REFUSED", "REJECTED"):
                return finish_clean(
                    ST_INFERENCE_FAILED,
                    inference_terminal=(actual_state == W.STATE_TERMINAL_FAILURE),
                    inference_state=actual_state, inference_healthy=False,
                    result_readable=result_readable, result_digest_ok=result_digest_ok,
                    uploaded_not_inferred=False,
                    degraded=(run.outcome == "REFUSED"),
                    degradation_code=(run.reason_code if run.outcome == "REFUSED" else ""),
                    reason_code=run.reason_code, detail=run.detail or readback_detail,
                    receipt=receipt, inference_run=run,
                    result_payload=(result_payload if result_readable else None),
                    **stored_kwargs,
                )
            # RETRY_PENDING / LEASE_HELD / FENCED_OUT etc.: no terminal result.
            return finish_clean(
                ST_INFERENCE_PENDING, inference_terminal=False,
                inference_state=actual_state, uploaded_not_inferred=True,
                reason_code=run.reason_code, detail=run.detail,
                receipt=receipt, inference_run=run, result_payload=None,
                **stored_kwargs,
            )

        now_iso = self._now_iso()
        authority = self._authority(record)
        admission = self._admission(record)
        deployment = self.interface.deployment
        protocol = record.protocol_version

        # Durable state is authoritative before any new capture request/status
        # or payload-provider call. A verified receipt resumes from its exact
        # persisted bytes and inference job; original upload/capture expiry is
        # irrelevant to a separately authorized inference grant.
        persisted, persisted_code, persisted_detail = self._resolve_existing_receipt(record)
        if persisted_code:
            ledger.append(f"PERSISTED_RECEIPT_REFUSED:{persisted_code}")
            return finish_clean(
                ST_UPLOAD_REJECTED, capture_requested=False, upload_rejected=True,
                reason_code=persisted_code, detail=persisted_detail,
            )
        if persisted is not None:
            stored_kwargs = dict(
                capture_requested=False, capture_status_claim=None,
                capture_status_verified=False, captured_claimed=False,
                captured_not_stored=False, durable_receipt=True,
                durable_receipt_id=persisted.receipt_id,
                upload_bytes_sha256=persisted.bytes_sha256,
                upload_byte_length=persisted.byte_length,
                yellow_led_eligible=self._yellow_eligible(persisted),
                yellow_led_claimed=False,
            )
            if payload is not None:
                if not isinstance(payload, (bytes, bytearray)):
                    payload_digest = ""
                    payload_length = -1
                else:
                    payload_digest = hashlib.sha256(bytes(payload)).hexdigest()
                    payload_length = len(payload)
                if (
                    payload_length != persisted.byte_length
                    or payload_digest != persisted.bytes_sha256
                ):
                    ledger.append("PERSISTED_RECEIPT_CONFLICTING_BYTES")
                    return finish_clean(
                        ST_UPLOAD_REJECTED, upload_rejected=True,
                        reason_code="PERSISTED_RECEIPT_BYTES_CONFLICT",
                        detail=("explicit caller bytes differ from the immutable persisted "
                                "receipt; no capture or upload transition was attempted"),
                        receipt=persisted, **stored_kwargs,
                    )
            ledger.append("PERSISTED_RECEIPT_RECONCILED")
            handoff = self.service._cp03_handoff(persisted, authority)
            return continue_from_receipt(persisted, handoff, stored_kwargs)

        # ---- 1. capture request (validated against trusted context) ---- #
        req_raw = build_capture_request(
            protocol_version=protocol, deployment=deployment,
            node_id=record.node_id, boot_id=record.boot_id,
            binding_revision=record.binding_revision, session_id=record.session_id,
            capture_id=record.capture_id, expires_at=record.capture_expires_at,
            sequence=capture_request_sequence, sent_at=now_iso,
        )
        context = admission.context
        req_outcome = SEAM.validate_capture_request_against_context(
            req_raw, context=context, expected_protocol_version=protocol,
        )
        ledger.append("CAPTURE_REQUEST_VALIDATED" if req_outcome.status is SEAM.OutcomeStatus.ACCEPTED
                      else f"CAPTURE_REQUEST_REJECTED:{req_outcome.reason_code}")
        if req_outcome.status is not SEAM.OutcomeStatus.ACCEPTED:
            return finish_clean(
                ST_CAPTURE_FAILED, capture_requested=False,
                reason_code=f"CAPTURE_REQUEST_INVALID: {req_outcome.reason_code}",
                detail=req_outcome.detail,
            )

        # Request expiry is enforced at the trusted clock before proceeding.
        if W.parse_utc(now_iso) >= W.parse_utc(record.capture_expires_at):
            return finish_clean(
                ST_CAPTURE_EXPIRED, capture_requested=True,
                reason_code="CAPTURE_REQUEST_EXPIRED",
                detail="owner capture request expiry passed before capture",
                timeout=True, timeout_stage="capture_request",
            )

        # ---- 2. capture status claim (correlated, classified) ---------- #
        status_claim = capture_status if capture_status is not None else self._status_for(record)
        status_outcome = None
        if status_claim is not None:
            try:
                st_raw = build_capture_status(
                    protocol_version=protocol, deployment=deployment,
                    node_id=record.node_id, boot_id=record.boot_id,
                    binding_revision=record.binding_revision, session_id=record.session_id,
                    capture_id=record.capture_id, status=status_claim,
                    sequence=capture_status_sequence, sent_at=now_iso,
                )
            except ValueError as exc:
                # An invalid claim is rejected fail-closed (never healthy).
                ledger.append("CAPTURE_STATUS_CLAIM_MALFORMED")
                return finish_clean(
                    ST_CAPTURE_DEGRADED, capture_requested=True,
                    capture_status_claim=str(status_claim),
                    reason_code="CAPTURE_STATUS_CLAIM_INVALID",
                    detail=f"malformed capture_status claim rejected: {exc}",
                    degraded=True, degradation_code="CAPTURE_STATUS_CLAIM_INVALID",
                )
            status_outcome = SEAM.validate_capture_status_against_context(
                st_raw, context=context, expected_protocol_version=protocol,
            )
        st_state, st_code, st_detail, st_terminal = classify_capture_status(
            req_outcome, status_outcome, now_utc=now_iso,
            request_expires_at=record.capture_expires_at,
            request_capture_id=record.capture_id,
        )
        ledger.append(f"CAPTURE_STATUS:{st_state}:{st_code}")
        captured_claimed = (st_state == ST_CAPTURED)
        if st_state in (ST_CAPTURE_FAILED, ST_CAPTURE_DEGRADED, ST_CAPTURE_TIMEOUT,
                        ST_CAPTURE_EXPIRED):
            degraded = st_state == ST_CAPTURE_DEGRADED
            return finish_clean(
                st_state if st_state != ST_CAPTURE_FAILED else ST_CAPTURE_FAILED,
                capture_requested=True,
                capture_status_claim=(status_claim if status_claim is not None else "absent"),
                capture_status_verified=(status_outcome is not None and
                                         status_outcome.status is SEAM.OutcomeStatus.ACCEPTED),
                captured_claimed=captured_claimed,
                captured_not_stored=captured_claimed,
                reason_code=st_code, detail=st_detail,
                degraded=degraded, degradation_code=(st_code if degraded else ""),
                timeout=(st_state in (ST_CAPTURE_TIMEOUT, ST_CAPTURE_EXPIRED)),
                timeout_stage=("capture_status" if st_state in (ST_CAPTURE_TIMEOUT, ST_CAPTURE_EXPIRED) else ""),
            )
        if st_state == ST_CAPTURING:
            return finish_clean(
                ST_CAPTURING, capture_requested=True,
                capture_status_claim=status_claim,
                capture_status_verified=True,
                reason_code="OK", detail="capture in progress (bounded; caller re-polls)",
            )

        # ---- 3. upload (only after a verified captured claim) ---------- #
        # captured claim alone is NOT stored; upload needs real bytes.
        try:
            raw = payload if payload is not None else self._payload_for(record)
        except Exception as exc:
            return finish_clean(
                ST_CAPTURED, capture_requested=True,
                capture_status_claim=status_claim, capture_status_verified=True,
                captured_claimed=True, captured_not_stored=True,
                reason_code="CAPTURE_PAYLOAD_UNAVAILABLE",
                detail=f"{type(exc).__name__}: {exc}",
            )

        upload_claim = build_image_upload(
            protocol_version=protocol, deployment=deployment,
            node_id=record.node_id, boot_id=record.boot_id,
            binding_revision=record.binding_revision, session_id=record.session_id,
            capture_id=record.capture_id, payload=raw,
            sequence=upload_sequence, sent_at=now_iso,
        )
        upload_outcome = SEAM.validate_image_upload_against_context(
            upload_claim, context=context, expected_protocol_version=protocol,
        )
        ledger.append("UPLOAD_CLAIM_VALIDATED" if upload_outcome.status is SEAM.OutcomeStatus.ACCEPTED
                      else f"UPLOAD_CLAIM_REJECTED:{upload_outcome.reason_code}")
        if upload_outcome.status is not SEAM.OutcomeStatus.ACCEPTED:
            return finish_clean(
                ST_UPLOAD_REJECTED, capture_requested=True,
                capture_status_claim=status_claim, capture_status_verified=True,
                captured_claimed=True, captured_not_stored=True, upload_rejected=True,
                reason_code=f"UPLOAD_CLAIM_INVALID: {upload_outcome.reason_code}",
                detail=upload_outcome.detail,
            )
        # Operational ingest (real JPEG validation + durable receipt).
        ingest = self.service.ingest(upload_claim, raw, admission=admission, authority=authority)
        if ingest.accepted and ingest.idempotent:
            ledger.append("UPLOAD_IDEMPOTENT_REPLAY")
        if not ingest.accepted:
            # Upload/submission rejected: captured but never stored.
            if ingest.conflict_recorded:
                # A conflicting durable receipt already exists for this capture.
                existing = self.service.receipt_store.lookup_by_receipt_id(
                    self._existing_receipt_id(record, admission, authority)
                ) if hasattr(self.service, "receipt_store") else None
                ledger.append(f"UPLOAD_REJECTED:{ingest.reason_code}")
                return finish_clean(
                    ST_UPLOAD_REJECTED, capture_requested=True,
                    capture_status_claim=status_claim, capture_status_verified=True,
                    captured_claimed=True, captured_not_stored=True, upload_rejected=True,
                    durable_receipt=(existing is not None),
                    durable_receipt_id=(existing.receipt_id if existing is not None else None),
                    reason_code=f"UPLOAD_CONFLICT: {ingest.reason_code}",
                    detail=ingest.detail,
                )
            ledger.append(f"UPLOAD_REJECTED:{ingest.reason_code}")
            return finish_clean(
                ST_UPLOAD_REJECTED, capture_requested=True,
                capture_status_claim=status_claim, capture_status_verified=True,
                captured_claimed=True, captured_not_stored=True, upload_rejected=True,
                reason_code=f"UPLOAD_REJECTED: {ingest.reason_code}", detail=ingest.detail,
            )
        receipt = ingest.receipt
        if receipt is None or receipt.status != "durable":
            return finish_clean(
                ST_UPLOAD_REJECTED, capture_requested=True,
                capture_status_claim=status_claim, capture_status_verified=True,
                captured_claimed=True, captured_not_stored=True, upload_rejected=True,
                reason_code="DURABLE_RECEIPT_NOT_COMMITTED",
                detail="ingest accepted but no committed durable receipt",
            )
        ledger.append("DURABLE_RECEIPT_COMMITTED")

        # Correlate the image_receipt claim against the upload claim.
        receipt_claim = build_image_receipt(
            receipt=receipt, protocol_version=protocol, deployment=deployment,
            node_id=record.node_id, boot_id=record.boot_id,
            binding_revision=record.binding_revision, session_id=record.session_id,
            sequence=upload_sequence + 1, sent_at=self._now_iso(),
        )
        receipt_outcome = SEAM.validate_image_receipt_against_context(
            receipt_claim, context=context, expected_protocol_version=protocol,
        )
        corr = SEAM.correlate_image_upload_and_receipt(upload_outcome, receipt_outcome)
        if corr.status is not SEAM.OutcomeStatus.ACCEPTED:
            # Receipt claim correlation failed — still a durable receipt on the
            # trusted side, but the down-claim is not corroborated.
            ledger.append(f"IMAGE_RECEIPT_CORRELATION_FAILED:{corr.reason_code}")

        stored_kwargs = dict(
            capture_requested=True,
            capture_status_claim=status_claim, capture_status_verified=True,
            captured_claimed=True, captured_not_stored=False,
            durable_receipt=True, durable_receipt_id=receipt.receipt_id,
            upload_bytes_sha256=receipt.bytes_sha256,
            upload_byte_length=receipt.byte_length,
        )
        # yellow: proposed only for a verified durable receipt (nonblocking 2 s pulse, never claimed).
        yellow_eligible = self._yellow_eligible(receipt)
        stored_kwargs["yellow_led_eligible"] = yellow_eligible
        stored_kwargs["yellow_led_claimed"] = False

        return continue_from_receipt(receipt, ingest.handoff, stored_kwargs)

    # -- yellow LED applicability (proposal-only; never claimed) -------- #
    def _yellow_eligible(self, receipt) -> bool:
        """Yellow is proposed ONLY for a verified durable receipt: the approved
        contract is a nonblocking 2-second pulse AFTER the backend durable
        upload receipt (duration, not a delay; never inference/model accuracy).
        CP04 claims NO LED and NO GPIO.

        P6-R16 (Directive 06): derived through the APPROVED CP04 yellow policy
        (`EV.yellow_led_eligibility`) against the TRUSTED clock, never through
        the CP02 receipt-shape proposal. A receipt whose commit instant is
        after the trusted clock is NOT eligible (fail closed)."""
        try:
            proposal = EV.yellow_led_eligibility(
                verified_durable_receipt=receipt,
                receipt_store=self.service.receipt_store,
                now_utc=self._now_iso(),
            )
            return bool(proposal.eligible and not proposal.yellow_led_claimed)
        except Exception:
            return False

    def _resolve_existing_receipt(self, record: CameraJobRecord):
        """Resolve and verify the durable receipt before any new capture.

        The CP02 identity policy is compared to the owner record, then the
        exact scoped object is re-read and digest/length/JPEG checked. Upload
        lease/capture expiry is deliberately not consulted here; inference
        authorization is checked separately by the worker's grant seam.

        Returns ``(receipt, code, detail)``; no row is ``(None, "", "")``.
        """
        store = self.service.receipt_store
        try:
            candidate = store.lookup(record.scope, record.capture_id)
        except Exception as exc:
            return None, "PERSISTED_RECEIPT_LOOKUP_FAILED", f"{type(exc).__name__}: {exc}"
        if candidate is None:
            return None, "", ""
        if not isinstance(candidate, STORE.CommittedReceipt):
            return None, "PERSISTED_RECEIPT_INVALID", "receipt store returned an invalid row type"
        if candidate.status != "durable":
            return None, "PERSISTED_RECEIPT_NOT_DURABLE", f"persisted receipt status is {candidate.status!r}"
        try:
            persisted = store.lookup_by_receipt_id(candidate.receipt_id)
        except Exception as exc:
            return None, "PERSISTED_RECEIPT_LOOKUP_FAILED", f"{type(exc).__name__}: {exc}"
        if not isinstance(persisted, STORE.CommittedReceipt) or persisted.status != "durable":
            return None, "PERSISTED_RECEIPT_NOT_PERSISTED", "receipt id did not resolve to a durable row"
        if (
            candidate.receipt_id != persisted.receipt_id
            or candidate.receipt_time_utc != persisted.receipt_time_utc
            or STORE.identity_mismatch_fields(
                STORE.receipt_identity_of(candidate), STORE.receipt_identity_of(persisted),
            )
        ):
            return None, "PERSISTED_RECEIPT_IDENTITY_MISMATCH", "receipt reference differs from its persisted row"
        try:
            expected_key = STORE.ProtectedByteStore.object_key_for(
                record.scope, persisted.bytes_sha256,
            )
            expected_identity = STORE.request_identity(
                scope=record.scope,
                capture_id=record.capture_id,
                job_id=record.capture_job_id,
                node_id=record.node_id,
                boot_id=record.boot_id,
                binding_revision=record.binding_revision,
                protocol_version=record.protocol_version,
                image_contract_version=record.protocol_version,
                media_type=JPEG.ALLOWED_MEDIA_TYPE,
                byte_length=persisted.byte_length,
                bytes_sha256=persisted.bytes_sha256,
                storage_object_key=expected_key,
            )
        except (STORE.StorageError, TypeError, ValueError) as exc:
            return None, "PERSISTED_RECEIPT_IDENTITY_MISMATCH", f"cannot derive expected object identity: {exc}"
        mismatches = STORE.identity_mismatch_fields(
            expected_identity, STORE.receipt_identity_of(persisted),
        )
        if mismatches:
            return None, "PERSISTED_RECEIPT_IDENTITY_MISMATCH", (
                "persisted receipt differs from the owner capture identity at fields: "
                + ", ".join(mismatches)
            )
        try:
            data = self.service.byte_store.get_bytes(record.scope, persisted.bytes_sha256)
        except STORE.StorageError as exc:
            return None, exc.code, exc.detail
        except Exception as exc:
            return None, "PERSISTED_RECEIPT_BYTES_READ_FAILED", f"{type(exc).__name__}: {exc}"
        if len(data) != persisted.byte_length:
            return None, "PERSISTED_RECEIPT_BYTES_LENGTH_MISMATCH", (
                f"stored bytes length {len(data)} != receipt length {persisted.byte_length}"
            )
        jpeg = JPEG.inspect_jpeg_bytes(
            data, expected_length=persisted.byte_length,
            expected_sha256=persisted.bytes_sha256,
        )
        if not jpeg.accepted:
            return None, "PERSISTED_RECEIPT_BYTES_INVALID", f"{jpeg.reason_code}: {jpeg.detail}"
        return persisted, "", ""

    # -- bounded batch seams -------------------------------------------- #
    def drain(self, **kwargs) -> List[LifecycleRun]:
        """Process every pending owner job once (bounded; no loop)."""
        return [self.run_once(rec, **kwargs) for rec in self.interface.pending_jobs()]

    def poll_due(self, **kwargs) -> List[LifecycleRun]:
        """Process scheduled owner jobs whose UTC due time has arrived."""
        now_iso = self._now_iso()
        return [self.run_once(rec, **kwargs) for rec in self.interface.due_jobs(now_iso)]
