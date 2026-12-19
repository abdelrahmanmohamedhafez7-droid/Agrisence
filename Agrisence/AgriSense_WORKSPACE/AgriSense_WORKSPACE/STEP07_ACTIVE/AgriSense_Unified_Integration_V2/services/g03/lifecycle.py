"""The G03 owner loop: durable G02 request → stored image → receipt → one inference result.

Order matters, and it is the order that makes every claim defensible:

1. **admit** — the G02 durable request and its binding must correspond, the capture must not be
   expired on the trusted clock, and the principal recorded on the job must still hold camera
   authority *now*. Nothing about the caller is trusted except which request it means.
2. **inspect** — the exact bytes are decoded. A refusal stores nothing.
3. **store** — bytes land in the protected store under their own digest.
4. **commit** — capture, image and receipt commit in one transaction, and the admission is
   re-verified *inside* it, so a revocation that landed between 1 and 4 refuses the receipt.
5. **register** — a deterministic inference job id derived from the receipt identity. Capture
   and inference identities stay separate values.
6. **run** — claim with a fencing token, run the approved model (or record an honest
   unavailability), publish exactly one terminal result.

The lifecycle never writes the scheduler store, never claims a physical capture, never
fabricates a label, and never lets a synthetic control's output be published as a model run.
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from datetime import datetime, timezone

import rfc8785

from services.g03 import admission as admission_module
from services.g03.bytes_store import ProtectedByteStore
from services.g03.constants import (
    CONTRACT_VERSION,
    EXECUTION_ACTUAL,
    EXECUTION_SYNTHETIC,
    MODEL_RUNTIME_UNAVAILABLE,
    OP_G03_STATE_READ,
    RECEIPT_IDENTITY_POLICY,
    STATE_INCONCLUSIVE,
    STATE_PENDING,
    STATE_SUCCEEDED,
    STATE_TERMINAL_FAILURE,
    STATE_UNAVAILABLE,
    STATUS_PENDING,
    STORED_BYTES_MISSING,
)
from services.g03.errors import G03Refused, G03Unavailable
from services.g03.jpeg import inspect_jpeg
from services.g03.model import ApprovedModelRuntime, RegistryPin, SyntheticFixturePredictor
from services.g03.store import G03Store, require_identity_fields, verify_stored

JOB_PROTOCOL_VERSION = "g03-inference-job/1.0"
#: A result may only be published as an operational one when the caller required the approved
#: model. A synthetic control sets ``require_actual_prediction=False`` explicitly.
DEFAULT_REQUIRE_ACTUAL = True


def inference_job_id(*, receipt_id: str, capture_id: str, scope: dict, identity: dict,
                     model_version: str) -> str:
    """Deterministic, process-independent inference identity.

    Derived from the durable receipt identity, never from a clock, a worker or a random value:
    two processes that see the same receipt must agree on the job, or the "one job per receipt"
    guarantee is fiction.
    """
    material = {
        "job_protocol_version": JOB_PROTOCOL_VERSION,
        "receipt_id": receipt_id,
        "capture_id": capture_id,
        "scope": scope,
        "receipt_identity_policy": RECEIPT_IDENTITY_POLICY,
        "receipt_identity_digest": identity.get("identity_digest")
        or hashlib.sha256(rfc8785.dumps(identity)).hexdigest(),
        "model_version": model_version,
    }
    digest = hashlib.sha256(rfc8785.dumps(material)).hexdigest()
    return "infjob-" + digest[:32]


@dataclass
class LifecycleResult:
    capture_id: str
    receipt_id: str | None
    job_id: str | None
    inference_state: str
    idempotent: bool = False

    def describe(self) -> dict:
        return {"capture_id": self.capture_id, "receipt_id": self.receipt_id,
                "job_id": self.job_id, "inference_state": self.inference_state,
                "idempotent": self.idempotent,
                "inference_completion": self.inference_state in (STATE_SUCCEEDED,
                                                                 STATE_INCONCLUSIVE)}


class CameraLifecycle:
    """The G03 owner for one allocation."""

    def __init__(self, *, allocation: str, g03_root: str, authority, clock=None,
                 predictor=None, environment: str = "broker", repo_root: str | None = None,
                 observer=None, require_actual_prediction: bool = DEFAULT_REQUIRE_ACTUAL):
        from services.g03.g02_source import G02RequestSource

        self.allocation = os.path.abspath(str(allocation))
        self.environment = environment
        self.repo_root = os.path.abspath(str(repo_root or self.allocation))
        self.observers: list = []

        def observe(operation_id: str, path: str) -> None:
            for observer_fn in self.observers:
                observer_fn(operation_id, path)

        if observer is not None:
            self.observers.append(observer)
        self.clock = clock or admission_module.TrustedClock()
        self.authority = authority
        self.source = G02RequestSource(self.allocation, observer=observe)
        self.bytes = ProtectedByteStore(os.path.join(str(g03_root), "protected"), observer=observe)
        self.store = G03Store(os.path.join(str(g03_root), "state"), environment=environment,
                              observer=observe)
        self.predictor = predictor
        self.require_actual_prediction = bool(require_actual_prediction)
        self.pin: RegistryPin | None = None

    # -- construction ------------------------------------------------------ #
    @classmethod
    def open(cls, *, allocation: str, g03_root: str, authority, **kwargs) -> "CameraLifecycle":
        lifecycle = cls(allocation=allocation, g03_root=g03_root, authority=authority, **kwargs)
        lifecycle.bytes.install()
        lifecycle.store.install()
        return lifecycle

    def observe_with(self, observer) -> None:
        self.observers.append(observer)

    # -- 1..5: ingest ------------------------------------------------------ #
    def ingest(self, *, binding: dict, raw_bytes, request_id: str | None = None,
               capture_id: str | None = None, media_type: str = "image/jpeg") -> dict:
        """Admit, validate, store, commit a receipt and register the inference job."""
        moment = self.clock.utc()
        if request_id is None and capture_id is None:
            # a caller may address the capture by its server-derived identity, never by
            # inventing one; the binding's own capture_id is that identity
            capture_id = (binding or {}).get("capture_id")
        admission = admission_module.admit(self.source, request_id=request_id,
                                           capture_id=capture_id, binding=binding,
                                           clock=self.clock, authority=self.authority)
        evidence = inspect_jpeg(raw_bytes, media_type=media_type)
        object_key = self.bytes.put(admission.scope, bytes(raw_bytes), evidence.bytes_sha256)

        def precommit(connection) -> None:
            # the final revalidation, INSIDE the receipt transaction
            admission_module.admit(self.source, request_id=admission.request_id,
                                   binding=binding, clock=self.clock,
                                   authority=self.authority)

        receipt = self.store.commit_receipt(admission=admission, evidence=evidence,
                                            object_key=object_key, moment=moment,
                                            precommit=precommit)
        recorded = self.store.receipt(admission.capture_id)
        identity = recorded["identity"] if recorded else receipt["identity"]
        require_identity_fields(identity)
        stored = verify_stored(recorded or {"identity": identity}, byte_store=self.bytes)

        pin, predictor = self._model_context()
        job_id = inference_job_id(receipt_id=receipt["receipt_id"],
                                  capture_id=admission.capture_id, scope=admission.scope,
                                  identity=identity,
                                  model_version=pin.version if pin else "unavailable")
        job = self.store.enqueue_inference(capture_id=admission.capture_id,
                                           receipt_id=receipt["receipt_id"], job_id=job_id,
                                           moment=moment)
        return {"capture_id": admission.capture_id, "request_id": admission.request_id,
                "receipt_id": receipt["receipt_id"], "receipt": receipt,
                "job_id": job["job_id"], "inference_state": job["state"],
                "idempotent": receipt["idempotent"],
                "image": {"byte_length": evidence.byte_length,
                          "bytes_sha256": evidence.bytes_sha256,
                          "width": evidence.width, "height": evidence.height,
                          "object_key": object_key,
                          "stored_readback_bytes": len(stored)},
                "capture_identity": admission.capture_id,
                "inference_identity": job["job_id"],
                "binding_digest": admission.binding_digest,
                "contract_version": CONTRACT_VERSION,
                "evidence_tier": "DURABLE_UPLOAD_RECEIPT",
                "physical_capture_claimed": False}

    # -- 6: inference ------------------------------------------------------ #
    def run_inference(self, job_id: str, *, worker_id: str, lease_s: float = 60.0,
                      max_attempts: int = 3) -> dict:
        """Claim one job and settle it: a terminal result, an abstention, or unavailability."""
        moment = self.clock.utc()
        attempt = self.store.claim(job_id, worker_id=worker_id, lease_s=lease_s,
                                   moment=moment, max_attempts=max_attempts)
        job = self.store.job(job_id)
        receipt = self.store.receipt(job["capture_id"])
        if receipt is None:
            return self.store.complete(
                job_id, attempt=attempt, state=STATE_TERMINAL_FAILURE, moment=moment,
                payload={"failure_code": STORED_BYTES_MISSING,
                         "failure_detail": "the job references a receipt that does not exist",
                         "execution_class": EXECUTION_SYNTHETIC if self.predictor else
                         "UNSPECIFIED"})
        try:
            image_bytes = verify_stored(receipt, byte_store=self.bytes)
        except G03Refused as exc:
            return self.store.complete(job_id, attempt=attempt, state=STATE_TERMINAL_FAILURE,
                                       moment=moment,
                                       payload={"failure_code": exc.code,
                                                "failure_detail": exc.detail})
        pin, predictor = self._model_context()
        if predictor is None or pin is None:
            return self.store.complete(
                job_id, attempt=attempt, state=STATE_UNAVAILABLE, moment=moment,
                payload={"unavailable_reason": MODEL_RUNTIME_UNAVAILABLE,
                         "missing_modules": list(pin.missing_modules) if pin else [],
                         "registry_pin": pin.describe() if pin else None,
                         "execution_class": "NOT_EXECUTED"})
        try:
            prediction = predictor.predict(image_bytes=image_bytes, pin=pin)
        except G03Unavailable as exc:
            return self.store.complete(
                job_id, attempt=attempt, state=STATE_UNAVAILABLE, moment=moment,
                payload={"unavailable_reason": exc.code, "unavailable_detail": exc.detail,
                         "registry_pin": pin.describe() if pin else None,
                         "execution_class": "NOT_EXECUTED"})
        execution_class = getattr(predictor, "execution_class", "UNSPECIFIED")
        if self.require_actual_prediction and execution_class != EXECUTION_ACTUAL:
            # a control's predictor may not publish an operational result
            return self.store.complete(
                job_id, attempt=attempt, state=STATE_UNAVAILABLE, moment=moment,
                payload={"unavailable_reason": "SYNTHETIC_RESULT_NOT_PUBLISHABLE",
                         "execution_class": "NOT_EXECUTED",
                         "registry_pin": pin.describe() if pin else None})
        payload = self._result_payload(job=job, receipt=receipt, pin=pin,
                                      prediction=prediction, image_bytes=image_bytes,
                                      attempt=attempt, execution_class=execution_class)
        state = STATE_INCONCLUSIVE if prediction.get("inconclusive") else STATE_SUCCEEDED
        return self.store.complete(job_id, attempt=attempt, state=state, payload=payload,
                                   moment=moment)

    def drain(self, *, worker_id: str, limit: int = 8, lease_s: float = 60.0) -> list[dict]:
        """Run every claimable job once. Ordering is durable order, not arrival order."""
        outcomes = []
        for job in self.store.jobs():
            if job["state"] not in (STATE_PENDING, "RETRY_PENDING", STATE_UNAVAILABLE):
                continue
            if len(outcomes) >= limit:
                break
            try:
                outcomes.append(self.run_inference(job["job_id"], worker_id=worker_id,
                                                   lease_s=lease_s))
            except G03Refused as exc:
                outcomes.append({"job_id": job["job_id"], "state": "REFUSED",
                                 "code": exc.code, "detail": exc.detail})
        return outcomes

    def _result_payload(self, *, job, receipt, pin, prediction, image_bytes, attempt,
                        execution_class) -> dict:
        moment = self.clock.utc()
        identity = receipt["identity"]
        return {
            "job_id": job["job_id"], "capture_id": job["capture_id"],
            "receipt_id": job["receipt_id"], "scope": identity["scope"],
            "media_type": identity["media_type"], "byte_length": identity["byte_length"],
            "bytes_sha256": identity["bytes_sha256"],
            "storage_object_key": identity["storage_object_key"],
            "receipt_identity_policy": identity.get("identity_policy",
                                                    RECEIPT_IDENTITY_POLICY),
            "registry_pin": pin.describe() if pin else None,
            "execution_class": execution_class,
            "prediction": {"label": prediction.get("label"),
                           "confidence": prediction.get("confidence"),
                           "inconclusive": bool(prediction.get("inconclusive"))},
            "diagnosis_confirmed": False, "automatic_treatment": False,
            "attempt": {"number": attempt["attempt"],
                        "fencing_token": attempt["fencing_token"],
                        "worker_id": attempt["worker_id"], "lease_id": attempt["lease_id"],
                        "completed_at_utc": moment.isoformat()},
            "runtime": {"python": __import__("sys").version.split()[0],
                        "decoder": receipt.get("identity", {}).get("decoder", "unknown")},
            "contract_version": CONTRACT_VERSION,
        }

    # -- model context ----------------------------------------------------- #
    def _model_context(self):
        """(pin, predictor): the composed predictor, or the honest absence of one."""
        if self.pin is None:
            try:
                from services.g03.model import load_approved_pin

                self.pin = load_approved_pin(self.repo_root)
            except G03Refused:
                self.pin = None
        if self.predictor is not None:
            return self.pin, self.predictor
        if self.pin is not None and self.pin.runtime_available:
            return self.pin, ApprovedModelRuntime(self.pin)
        return self.pin, None

    # -- reporting --------------------------------------------------------- #
    def status(self, capture_id: str) -> dict:
        return self.store.status(capture_id)

    def reconcile(self) -> dict:
        summary = self.store.reconcile(byte_store=self.bytes, moment=self.clock.utc())
        summary["g02_pending_requests"] = len(self.source.pending_requests())
        summary["contract_version"] = CONTRACT_VERSION
        return summary


def reingest_check(lifecycle: CameraLifecycle, *, capture_id: str) -> bytes:
    """Re-read the durable bytes for a capture; a receipt row is not durability."""
    receipt = lifecycle.store.receipt(capture_id)
    if receipt is None:
        raise G03Refused(STORED_BYTES_MISSING, f"{capture_id!r} has no durable receipt")
    return verify_stored(receipt, byte_store=lifecycle.bytes)


__all__ = ["CameraLifecycle", "DEFAULT_REQUIRE_ACTUAL", "JOB_PROTOCOL_VERSION", "LifecycleResult",
           "inference_job_id", "reingest_check"]
