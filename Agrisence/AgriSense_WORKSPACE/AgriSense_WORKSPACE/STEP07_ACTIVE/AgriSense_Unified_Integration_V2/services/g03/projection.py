"""The G03 → G02/P7 consumer projection: scoped, read-only, and explicit about what is missing.

A consumer asking "what happened to this capture?" must be able to tell six different situations
apart without guessing:

1. nothing was admitted for it (``NO_ADMITTED_CAPTURE``);
2. a capture was admitted but no durable receipt exists yet (``PENDING_CAPTURE``);
3. the bytes are durable and inference has not been published (``INFERENCE_PENDING`` and its
   retry/lease sub-states);
4. an attributed result exists (``RESULT_AVAILABLE``) -- with the model version, the image
   digest, the execution class and the release classification attached;
5. a result exists but is inconclusive (``INCONCLUSIVE``);
6. no result is possible and the reason is stated (``UNAVAILABLE_OR_DEGRADED``,
   ``TERMINAL_FAILURE``).

The projection never mutates anything: it opens the G03 store read-only (``query_only``), it reads
the G02 request through the read-only source G03 already owns, and it returns plain data. The
consumer boundary is therefore a *view*, not a second writer. P7 delivery is deliberately absent:
this module states what could be delivered, and does not deliver it.

GC-G03-S02 / CP02.5.
"""
from __future__ import annotations

import hashlib
import json

from services.g03.constants import (AUTHORITY_NOT_HELD, EXECUTION_ACTUAL, NO_TRUSTED_ADMISSION,
                                    SCOPE_MISMATCH, STATUS_AVAILABLE, STATUS_FAILED,
                                    STATUS_INCONCLUSIVE, STATUS_PENDING, STATUS_UNAVAILABLE)
from services.g03.errors import G03Refused

PROJECTION_VERSION = "g03-consumer-projection/1.0"

#: Projection stages. Each one is a different sentence for a consumer, never a collapsed "done".
STAGE_NOT_ADMITTED = "NO_ADMITTED_CAPTURE"
STAGE_PENDING_CAPTURE = "PENDING_CAPTURE"
STAGE_DURABLE_RECEIPT = "DURABLE_UPLOAD_RECEIPT"
STAGE_INFERENCE_PENDING = "INFERENCE_PENDING"
STAGE_INFERENCE_RETRY = "INFERENCE_RETRY_PENDING"
STAGE_RESULT_AVAILABLE = "RESULT_AVAILABLE"
STAGE_INCONCLUSIVE = "INCONCLUSIVE"
STAGE_UNAVAILABLE = "UNAVAILABLE_OR_DEGRADED"
STAGE_FAILED = "TERMINAL_FAILURE"

#: What a P7 consumer may say at each stage. Prose, because "show a label" is an interface
#: decision that must be made explicitly rather than inferred from a null.
CONSUMER_GUIDANCE = {
    STAGE_NOT_ADMITTED: "no capture has been admitted for this scope",
    STAGE_PENDING_CAPTURE: "a capture is pending; no durable bytes are recorded yet",
    STAGE_DURABLE_RECEIPT: "the upload is durable; inference has not started",
    STAGE_INFERENCE_PENDING: "inference is running; no result may be shown yet",
    STAGE_INFERENCE_RETRY: "inference will be retried; no result may be shown yet",
    STAGE_RESULT_AVAILABLE: "a model result exists: show it with its class, version and "
                            "development-only status",
    STAGE_INCONCLUSIVE: "the model could not decide; do not show a label",
    STAGE_UNAVAILABLE: "the model could not run; do not show a label",
    STAGE_FAILED: "inference failed terminally; do not show a label",
}

#: Never emitted from this boundary: delivery, notification and physical actuation.
NOT_EMITTED = ("notification", "delivery", "physical_capture", "treatment_recommendation",
               "hardware_activation")


def _stage_of(capture: dict | None, job: dict | None) -> str:
    if capture is None:
        return STAGE_NOT_ADMITTED
    if not capture.get("receipt"):
        return STAGE_PENDING_CAPTURE
    if job is None:
        return STAGE_DURABLE_RECEIPT
    state = job["state"]
    return {"PENDING": STAGE_INFERENCE_PENDING,
            "CLAIMED_OR_RUNNING": STAGE_INFERENCE_PENDING,
            "RETRY_PENDING": STAGE_INFERENCE_RETRY,
            "SUCCEEDED": STAGE_RESULT_AVAILABLE,
            "INCONCLUSIVE": STAGE_INCONCLUSIVE,
            "UNAVAILABLE_OR_DEGRADED": STAGE_UNAVAILABLE,
            "TERMINAL_FAILURE": STAGE_FAILED}.get(state, STAGE_INFERENCE_PENDING)


class ConsumerProjection:
    """A read-only view over one allocation's G03 state, for the existing G02/P7 boundary."""

    def __init__(self, store, *, source=None, p6_audit: dict | None = None):
        self.store = store
        self.source = source
        self.p6_audit = p6_audit

    # -- one capture -------------------------------------------------------- #
    def project(self, capture_id: str) -> dict:
        capture = self.store.capture(capture_id)
        # GC-G03-S03-R1: ``capture()`` carries a *reference* to the receipt, not its identity
        # fields. Reading the view from that reference produced an empty receipt section --
        # a projection that silently omits the digest it is projecting is worse than none.
        receipt = self.store.receipt(capture_id) if capture else None
        job = (capture or {}).get("inference")
        result = self.store.result(job["job_id"]) if job else None
        stage = _stage_of(capture, job)
        payload = (result or {}).get("payload") or {}
        prediction = payload.get("prediction") or {}
        provenance = payload.get("prediction_provenance") or {}
        projection = {
            "projection_version": PROJECTION_VERSION,
            "capture_id": capture_id,
            "stage": stage,
            "consumer_guidance": CONSUMER_GUIDANCE[stage],
            "label_visible": stage == STAGE_RESULT_AVAILABLE,
            "receipt": self._receipt_view(receipt),
            "inference": self._inference_view(job, result),
            "result": (self._result_view(result, prediction, provenance)
                       if result is not None else None),
            "degraded_reason": self._degraded_reason(stage, job, result),
            "p6_correspondence": self._p6_view(),
            "not_emitted_by_this_boundary": list(NOT_EMITTED),
            "mutates_g02_state": False,
        }
        projection["projection_digest"] = hashlib.sha256(
            json.dumps(projection, sort_keys=True).encode("utf-8")).hexdigest()
        return projection

    # -- the caller-facing entry point, and the only one -------------------- #
    def project_for(self, *, capture_id: str, actor, authority, permission: str = "device:manage",
                     farm: str | None = None, plot: str | None = None) -> dict:
        """Project one capture for a caller, with the caller's authority re-derived first.

        GC-G03-S03 / CP02.3C. A capture id is an ADDRESS, never an authorization. Anyone who
        can type one must still hold the permission *in that capture's own scope*, so the
        scope is resolved from durable state -- not from the caller's claim about it -- and a
        caller that also names a scope must agree with it. A refusal here is the whole point:
        an id that merely exists is not a right to read it.
        """
        if actor is None or authority is None:
            raise G03Refused(AUTHORITY_NOT_HELD,
                             "a projection for a caller requires an authenticated actor and an "
                             "authority to re-derive it against")
        capture = self.store.capture(capture_id)
        if capture is None:
            # indistinguishable from "not yours": an unknown id must not become an oracle
            raise G03Refused(NO_TRUSTED_ADMISSION,
                             f"no admitted capture {capture_id!r} in this allocation")
        # the scope is the one the CAPTURE was admitted under, read from durable state; an
        # absent scope is a refusal, never an allocation-wide grant
        scope = capture.get("scope") or {}
        if not scope.get("farm"):
            receipt = self.store.receipt(capture_id) or {}
            scope = (receipt.get("identity") or {}).get("scope") or {}
        scope_farm, scope_plot = scope.get("farm"), scope.get("plot")
        if not scope_farm:
            raise G03Refused(SCOPE_MISMATCH,
                             f"capture {capture_id!r} carries no authorization scope, so no "
                             f"caller can be authorized against it")
        if (farm is not None and farm != scope_farm) or (plot is not None and plot != scope_plot):
            raise G03Refused(SCOPE_MISMATCH,
                             f"the projection was requested for {farm}/{plot} but the capture "
                             f"is {scope_farm}/{scope_plot}")
        try:
            authority.require(actor, permission, farm=scope_farm, plot=scope_plot)
        except Exception as exc:                       # noqa: BLE001 - translated, not masked
            # one vocabulary at this boundary: a caller should not have to know G01's
            # exception classes to know whether it may read a capture
            from services.g03.constants import AUTHORITY_REVOKED

            code = AUTHORITY_REVOKED if "revok" in str(exc).lower() else AUTHORITY_NOT_HELD
            raise G03Refused(code, f"{permission} at {scope_farm}/{scope_plot}: {exc}") from exc
        projection = self.project(capture_id)
        projection["scoped"] = {"permission": permission, "farm": scope_farm, "plot": scope_plot,
                               "authority_revalidated": True,
                               "capture_id_treated_as_authorization": False}
        return projection

    # -- one G02 request ---------------------------------------------------- #
    def project_request(self, request_id: str) -> dict:
        """Resolve a G02 camera request to its capture projection, read-only on both sides."""
        request = None
        if self.source is not None:
            try:
                request = self.source.request(request_id)
            except Exception:                                  # noqa: BLE001 - absent is a state
                request = None
        if request is None:
            return {"projection_version": PROJECTION_VERSION, "request_id": request_id,
                    "stage": STAGE_NOT_ADMITTED,
                    "consumer_guidance": CONSUMER_GUIDANCE[STAGE_NOT_ADMITTED],
                    "label_visible": False, "receipt": None, "inference": None,
                    "result": None, "degraded_reason": "G02_REQUEST_NOT_READABLE",
                    "p6_correspondence": self._p6_view(),
                    "not_emitted_by_this_boundary": list(NOT_EMITTED),
                    "mutates_g02_state": False}
        detail = request.get("detail") or {}
        binding = detail.get("capture_binding") or {}
        projection = self.project(binding.get("capture_id") or "")
        projection["request_id"] = request_id
        projection["request_state"] = request.get("state")
        return projection

    # -- views -------------------------------------------------------------- #
    @staticmethod
    def _receipt_view(receipt: dict | None) -> dict | None:
        if not receipt:
            return None
        identity = receipt.get("identity") or {}
        return {"receipt_id": receipt.get("receipt_id"),
                "receipt_at_utc": receipt.get("receipt_at_utc"),
                "bytes_sha256": identity.get("bytes_sha256"),
                "byte_length": identity.get("byte_length"),
                "media_type": identity.get("media_type"),
                "object_key": identity.get("storage_object_key"),
                "scope": identity.get("scope"),
                "durable": True}

    @staticmethod
    def _inference_view(job: dict | None, result: dict | None) -> dict | None:
        if job is None:
            return None
        return {"job_id": job["job_id"], "state": job["state"], "attempt": job["attempt"],
                "fencing_token": job["fencing_token"],
                "claimed_by": job.get("worker_id"),
                "lease_expires_at_utc": job.get("lease_expires_at_utc"),
                "last_reason": job.get("last_reason"),
                "result_published": result is not None}

    @staticmethod
    def _result_view(result: dict, prediction: dict, provenance: dict) -> dict:
        return {"result_digest": result.get("result_digest"),
                "execution_class": result.get("execution_class"),
                "published_at_utc": result.get("published_at_utc"),
                "label": prediction.get("label"),
                "confidence": prediction.get("confidence"),
                "confidence_unit": prediction.get("confidence_unit"),
                "inconclusive": bool(prediction.get("inconclusive")),
                "image_sha256": prediction.get("image_sha256"),
                "model_version": provenance.get("model_version"),
                "release_status": provenance.get("release_status"),
                "model_qualification_claimed": provenance.get("model_qualification_claimed"),
                "class_map_sha256": provenance.get("class_map_sha256"),
                "package_manifest_sha256": provenance.get("package_manifest_sha256"),
                "attribution": result.get("payload", {}).get("attribution"),
                "operational": result.get("execution_class") == EXECUTION_ACTUAL,
                "diagnosis_confirmed": False}

    @staticmethod
    def _degraded_reason(stage: str, job: dict | None, result: dict | None) -> str | None:
        payload = (result or {}).get("payload") or {}
        if stage == STAGE_UNAVAILABLE:
            return payload.get("unavailable_reason") or (job or {}).get("last_reason")
        if stage == STAGE_FAILED:
            return payload.get("failure_code") or (job or {}).get("last_reason")
        if stage == STAGE_INCONCLUSIVE:
            return payload.get("inconclusive_reason") or "MODEL_INCONCLUSIVE"
        return None

    def _p6_view(self) -> dict:
        """Manifest correspondence for every adopted P6 artifact, as audited -- or unknown."""
        if not self.p6_audit:
            return {"audited": False, "reason": "P6_AUDIT_NOT_SUPPLIED_TO_THIS_PROJECTION",
                    "artifact_manifest_correspondence": None}
        sources = self.p6_audit.get("sources") or []
        return {"audited": True, "verdict": self.p6_audit.get("verdict"),
                "pin": self.p6_audit.get("pin"),
                "artifact_manifest_correspondence": [
                    {"artifact": item.get("path"), "sha256": item.get("sha256"),
                     "published_sha256": item.get("published_sha256"),
                     "matches_manifest": item.get("matches_published")}
                    for item in sources]}


def status_tokens() -> dict:
    """The status vocabulary this projection speaks, so a consumer can map it explicitly."""
    return {name: value for name, value in
            (("available", STATUS_AVAILABLE), ("inconclusive", STATUS_INCONCLUSIVE),
             ("unavailable", STATUS_UNAVAILABLE), ("failed", STATUS_FAILED),
             ("pending", STATUS_PENDING))}


__all__ = ["CONSUMER_GUIDANCE", "ConsumerProjection", "NOT_EMITTED",
           "PROJECTION_VERSION",
           "STAGE_DURABLE_RECEIPT", "STAGE_FAILED", "STAGE_INCONCLUSIVE",
           "STAGE_INFERENCE_PENDING", "STAGE_INFERENCE_RETRY", "STAGE_NOT_ADMITTED",
           "STAGE_PENDING_CAPTURE", "STAGE_RESULT_AVAILABLE", "STAGE_UNAVAILABLE",
           "status_tokens"]
