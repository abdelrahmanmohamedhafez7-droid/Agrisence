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
from services.g03 import crop_binding as crop_binding_module
from services.g03 import pin as pin_module
from services.g03.bytes_store import ProtectedByteStore
from services.g03.constants import (  # noqa: F401
    STATE_CLAIMED,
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
    CROP_SCOPE_MISMATCH,
    CROP_SESSION_CHANGED,
)
from services.g03.exclusion import authority_exclusion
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
                 observer=None, require_actual_prediction: bool = DEFAULT_REQUIRE_ACTUAL,
                 exclusion_timeout_s: float = 5.0, opener=None, crop_binding_provider=None,
                 crop_revalidator=None):
        from services.g03.g02_source import G02RequestSource

        self.allocation = os.path.abspath(str(allocation))
        self.environment = environment
        self.repo_root = os.path.abspath(str(repo_root or self.allocation))
        self.observers: list = []
        #: F-02 seam. Production resolves each capture's crop from its authoritative crop
        #: session and passes it to ``ingest``; a control or a qualification may supply the
        #: binding it is exercising through this provider instead of the G01 session list.
        #: There is NO default: absent provider plus absent binding is a refusal, so a
        #: production caller that forgets the crop cannot silently get the cucumber model.
        self._crop_binding_provider = crop_binding_provider
        #: UX-CP05 P0-3. The provider resolves a crop; the revalidator asks the same
        #: authority again *inside* the protected receipt interval, so a session that
        #: ended or changed between the first read and the commit is refused rather than
        #: committed against a binding the farm no longer holds. Production supplies
        #: both; a control that supplies neither records that it did not revalidate.
        self._crop_revalidator = crop_revalidator

        def observe(operation_id: str, path: str) -> None:
            for observer_fn in self.observers:
                observer_fn(operation_id, path)

        if observer is not None:
            self.observers.append(observer)
        self.clock = clock or admission_module.TrustedClock()
        self.authority = authority
        #: GC-G03-S03 / CP02.2. The accepted A6 instrumentation. When the A6 campaign supplies
        #: one ledger, every authoritative open this lifecycle performs -- G02 request reads,
        #: G03 state reads and writes, and the delegated G01 ordering guard -- is observed by
        #: that one ledger, so the reconciled population is the real one rather than a probe.
        self.opener = opener
        self.source = G02RequestSource(self.allocation, observer=observe, opener=opener)
        self.bytes = ProtectedByteStore(os.path.join(str(g03_root), "protected"), observer=observe)
        self.store = G03Store(os.path.join(str(g03_root), "state"), environment=environment,
                              observer=observe, opener=opener)
        self.predictor = predictor
        self.require_actual_prediction = bool(require_actual_prediction)
        #: F-02: one pin and one runtime PER CROP. A single field here would let the first
        #: capture's crop decide the second capture's model.
        self._pins: dict[str, RegistryPin] = {}
        self._runtimes: dict[str, object] = {}
        #: GC-G03-S02: how long a protected effect may wait for the G01 store's writer
        #: exclusion before the effect is refused. A refusal is the correct outcome here: a
        #: protected effect may not be committed on a read whose exclusion was not held.
        self.exclusion_timeout_s = float(exclusion_timeout_s)
        self._approved_runtime = None
        self.last_exclusion: dict | None = None
        self.exclusion_records: list = []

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
               capture_id: str | None = None, media_type: str = "image/jpeg",
               crop_binding: dict | None = None, crop_revalidator=None) -> dict:
        """Admit, validate, store, commit a receipt and register the inference job.

        ``crop_binding`` is the F-02 crop identity the caller resolved from the authoritative
        crop session. It is **required**: a capture whose crop nobody resolved is a capture no
        model may score, and admitting one would recreate exactly the defect this contract
        exists to remove.
        """
        if crop_binding is None and self._crop_binding_provider is not None:
            crop_binding = self._crop_binding_provider()
        crop_binding = crop_binding_module.require_bound(crop_binding)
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

        # GC-G03-S02: the protected interval. From the FINAL authorization read until the
        # receipt (and the inference job that carries it) commits, G03 holds the G01
        # authority store's own writer exclusion. A revocation therefore either committed
        # before this interval -- and the read inside it observes it -- or cannot commit
        # inside it. A G03 transaction alone could never have closed this: it locks
        # g03.sqlite3, not authority.sqlite3.
        exclusion = None
        try:
            with authority_exclusion(db_path=self._authority_path(),
                                     timeout_s=self.exclusion_timeout_s, opener=self.opener,
                                     caller="g03-capture-receipt") as (exclusion, _excluded):
                result = self._commit_inside(exclusion, _excluded, admission=admission,
                                             binding=binding, evidence=evidence,
                                             object_key=object_key, moment=moment,
                                             crop_binding=crop_binding,
                                             crop_revalidator=crop_revalidator)
        finally:
            # the interval is recorded whether it commits or refuses, and AFTER it is
            # released: an interval that claims to be held when it is not would be a lie in
            # the evidence
            if exclusion is not None:
                self.last_exclusion = exclusion.describe()
                self.exclusion_records.append(self.last_exclusion)
        result["exclusion"] = self.last_exclusion
        return result

    def _check_binding_scope(self, *, admission, crop_binding: dict) -> None:
        """P0-3: the crop identity must be of exactly the scope the receipt is admitted in.

        A binding resolved for ``farm-a/plot-1`` may never be committed onto a capture whose
        admission named another scope: that would attach one plot's crop to another plot's
        frame, which is the class of defect this contract exists to prevent.
        """
        scope = admission.scope or {}
        farm = str(scope.get("farm") or "").strip().lower()
        plot = scope.get("plot")
        plot = None if plot in (None, "") else str(plot).strip().lower()
        bound_farm = str(crop_binding.get("farm") or "").strip().lower()
        bound_plot = crop_binding.get("plot")
        bound_plot = None if bound_plot in (None, "", "*") else str(bound_plot).strip().lower()
        if bound_farm != farm or (bound_plot or None) != (plot or None):
            raise G03Refused(
                CROP_SCOPE_MISMATCH,
                f"the crop binding resolves {bound_farm}/{bound_plot or '*'} but the capture "
                f"is admitted for {farm}/{plot or '*'}; a binding is never re-scoped")

    def _revalidate_crop(self, *, admission, crop_binding: dict, revalidator=None) -> dict:
        """Ask the authority again, and refuse a binding the farm no longer answers with.

        Returns the revalidation record that travels with the receipt. When no revalidator is
        supplied the record says so -- a receipt never claims a check that did not run.
        """
        revalidator = revalidator or self._crop_revalidator
        if revalidator is None:
            return {"revalidated": False,
                    "reason": "NO_AUTHORITATIVE_REVALIDATOR",
                    "detail": "this caller supplied a binding without an authority to "
                              "revalidate it against; the receipt records that."}
        again = revalidator()
        again = crop_binding_module.require_bound(again)
        self._check_binding_scope(admission=admission, crop_binding=again)
        before = crop_binding_module.stable_identity(crop_binding)
        after = crop_binding_module.stable_identity(again)
        if after != before:
            changed = sorted(key for key in before if before[key] != after[key])
            raise G03Refused(
                CROP_SESSION_CHANGED,
                "the plot's crop identity changed inside the protected interval "
                f"({', '.join(changed) or 'binding'}); the frame is refused rather than "
                "recorded against a crop the farm no longer declares")
        digest = hashlib.sha256(rfc8785.dumps(after)).hexdigest()
        return {"revalidated": True, "identity_digest": digest,
                "crop_session_id": after.get("crop_session_id")}

    def _commit_inside(self, exclusion, _excluded, *, admission, binding, evidence,
                   object_key, moment, crop_binding, crop_revalidator=None):
        """The guarded half of ingest: reread, revalidate, commit -- all inside the interval."""
        self._check_binding_scope(admission=admission, crop_binding=crop_binding)
        admission = admission_module.admit(self.source, request_id=admission.request_id,
                                           binding=binding, clock=self.clock,
                                           authority=self.authority,
                                           connection=_excluded)
        exclusion.revalidations += 1
        exclusion.note("final-authorization-read")

        def precommit(_g03_connection) -> None:
            # the final revalidation, INSIDE the receipt transaction and INSIDE the
            # exclusion: the same read, on the same authority state, that the commit
            # depends on. The read runs on the EXCLUDED authority connection -- the
            # transaction connection belongs to g03.sqlite3, a different database.
            admission_module.admit(self.source, request_id=admission.request_id,
                                   binding=binding, clock=self.clock,
                                   authority=self.authority, connection=_excluded)
            exclusion.revalidations += 1
            # P0-3: the crop identity is re-derived from the authority in the same interval.
            exclusion.note("crop-revalidation")

        revalidation = self._revalidate_crop(admission=admission, crop_binding=crop_binding,
                                             revalidator=crop_revalidator)
        receipt = self.store.commit_receipt(admission=admission, evidence=evidence,
                                            object_key=object_key, moment=moment,
                                            precommit=precommit, crop_binding=crop_binding)
        exclusion.effects_committed += 1
        exclusion.note("receipt-committed")
        recorded = self.store.receipt(admission.capture_id)
        identity = recorded["identity"] if recorded else receipt["identity"]
        require_identity_fields(identity)
        stored = verify_stored(recorded or {"identity": identity}, byte_store=self.bytes)

        if receipt["idempotent"]:
            # P0-2: a duplicate delivery returns what the farm *already committed* -- the
            # original binding, the original receipt, the original inference job -- even if the
            # plot's crop session has changed since. Returning a freshly resolved binding here
            # would tell the caller its frame was pinned to a crop it never was.
            stored_binding = self.store.crop_binding(admission.capture_id) or crop_binding
            capture = self.store.capture(admission.capture_id) or {}
            existing_job = capture.get("inference") or {}
            return {"capture_id": admission.capture_id, "request_id": admission.request_id,
                "receipt_id": receipt["receipt_id"], "receipt": receipt,
                "job_id": existing_job.get("job_id"), "inference_state": existing_job.get("state"),
                "idempotent": True,
                "image": {"byte_length": evidence.byte_length,
                          "bytes_sha256": evidence.bytes_sha256,
                          "width": evidence.width, "height": evidence.height,
                          "object_key": object_key,
                          "stored_readback_bytes": len(stored)},
                "capture_identity": admission.capture_id,
                "inference_identity": existing_job.get("job_id"),
                "binding_digest": admission.binding_digest,
                "contract_version": CONTRACT_VERSION,
                "evidence_tier": "DURABLE_UPLOAD_RECEIPT",
                "physical_capture_claimed": False,
                "crop_binding": stored_binding,
                "crop_revalidation": {"revalidated": False,
                                      "reason": "DUPLICATE_DELIVERY_ORIGINAL_RECORD",
                                      "detail": "the original receipt and binding are returned "
                                                "unchanged; nothing was re-resolved"},
                "exclusion": self.last_exclusion}

        pin, predictor = self._model_context(crop_binding.get("crop"), runtime=False)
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
            "physical_capture_claimed": False,
            "crop_binding": crop_binding,
            "crop_revalidation": revalidation,
            "exclusion": self.last_exclusion}

    # -- exclusion --------------------------------------------------------- #
    def _authority_path(self) -> str | None:
        """The authority store this lifecycle must exclude: the one its authority reads."""
        return getattr(self.authority, "db_path", None)

    def _revalidate_execution(self, job: dict, attempt: dict, exclusion,
                              connection=None) -> dict:
        """The execution-time authorization, re-derived and tied to the live claim.

        GC-G03-S02. Inference is a protected effect too: a model result published for a
        capture whose authority was revoked is exactly as fabricated as a receipt committed
        after revocation. So the same admission the receipt used is re-derived here, on the
        same durable request, inside the same exclusion, and the claim it is about to publish
        against must still be the current one.
        """
        capture = self.store.capture(job["capture_id"])
        binding = (capture or {}).get("binding")
        if not binding:
            # no admitted capture row: the durable request is the only binding there is, and
            # admit() compares every field of it against that same durable row
            binding = self.source.request(capture_id=job["capture_id"])["binding"]
        admission = admission_module.admit(
            self.source, request_id=(capture or {}).get("request_id"),
            capture_id=job["capture_id"], binding=binding, clock=self.clock,
            authority=self.authority, connection=connection)
        exclusion.revalidations += 1
        current = self.store.job(job["job_id"])
        if current is None or current["state"] != STATE_CLAIMED:
            raise G03Refused(CLAIM_NO_LONGER_CURRENT,
                             f"job {job['job_id']} is no longer claimed")
        for name in ("attempt", "fencing_token", "worker_id", "lease_id"):
            if str(current[name]) != str(attempt.get(name)):
                raise G03Refused(CLAIM_NO_LONGER_CURRENT,
                                 f"the live claim's {name} no longer matches this attempt")
        return admission

    def _request_id_for(self, job: dict) -> str | None:
        capture = self.store.capture(job["capture_id"])
        return capture["request_id"] if capture else None

    # -- 6: inference ------------------------------------------------------ #
    def _publish(self, *, job: dict, attempt: dict, state: str, payload: dict,
                 caller: str, require_authority: bool = True) -> dict:
        """Publish (or settle) one outcome, inside the protected interval.

        GC-G03-S02. A model result is a protected effect: it names a capture, an approved
        model and a claim, and it is exactly as fabricated if the authority behind the capture
        was revoked as a receipt would be. So the publication is ordered the same way the
        receipt is -- exclusion held, authority re-derived from durable state, claim still
        current -- and the commit happens inside that interval.

        An integrity refusal (missing/corrupt stored bytes) does not require authority: it
        asserts nothing about the world but the fact that G03 could not read its own bytes.
        """
        moment = self.clock.utc()
        if not require_authority:
            return self.store.complete(job["job_id"], attempt=attempt, state=state,
                                       payload=payload, moment=moment, now=self.clock.utc)
        exclusion = None
        try:
            with authority_exclusion(db_path=self._authority_path(),
                                     timeout_s=self.exclusion_timeout_s, opener=self.opener,
                                     caller=caller) as (exclusion, _excluded):
                self._revalidate_execution(self.store.job(job["job_id"]), attempt, exclusion,
                                           connection=_excluded)
                exclusion.note("final-authorization-read")
                result = self.store.complete(
                    job["job_id"], attempt=attempt, state=state, payload=payload,
                    moment=self.clock.utc(), now=self.clock.utc)
                exclusion.effects_committed += 1
                exclusion.note(f"result-published:{state}")
        finally:
            if exclusion is not None:
                self.last_exclusion = exclusion.describe()
                self.exclusion_records.append(self.last_exclusion)
        result["exclusion"] = self.last_exclusion
        return result

    def run_inference(self, job_id: str, *, worker_id: str, lease_s: float = 60.0,
                      max_attempts: int = 3) -> dict:
        """Claim one job and settle it: a terminal result, an abstention, or unavailability."""
        moment = self.clock.utc()
        attempt = self.store.claim(job_id, worker_id=worker_id, lease_s=lease_s,
                                   moment=moment, max_attempts=max_attempts)
        job = self.store.job(job_id)
        receipt = self.store.receipt(job["capture_id"])
        if receipt is None:
            return self._publish(
                job=job, attempt=attempt, state=STATE_TERMINAL_FAILURE,
                payload={"failure_code": STORED_BYTES_MISSING,
                         "failure_detail": "the job references a receipt that does not exist",
                         "execution_class": EXECUTION_SYNTHETIC if self.predictor else
                         "UNSPECIFIED"},
                caller="g03-inference-integrity", require_authority=False)
        try:
            image_bytes = verify_stored(receipt, byte_store=self.bytes)
        except G03Refused as exc:
            return self._publish(
                job=job, attempt=attempt, state=STATE_TERMINAL_FAILURE,
                payload={"failure_code": exc.code, "failure_detail": exc.detail},
                caller="g03-inference-integrity", require_authority=False)

        # F-02: the crop is the one recorded with the receipt. A legacy capture that recorded
        # none is refused by name rather than scored by whatever model the process happens to
        # hold -- and it keeps its history, unbound.
        binding = self.store.crop_binding(job["capture_id"])
        try:
            binding = crop_binding_module.require_bound(binding)
        except G03Refused as exc:
            return self._publish(
                job=job, attempt=attempt, state=STATE_UNAVAILABLE,
                payload={"unavailable_reason": exc.code, "unavailable_detail": exc.detail,
                         "crop_binding": crop_binding_module.unbound(
                             capture_id=job["capture_id"], reason=exc.code),
                         "execution_class": "NOT_EXECUTED"},
                caller="g03-inference-unbound")
        # P0-1: the model that executes is the one the receipt pinned, verified against the
        # artifacts on disk -- never whatever the registry says now.
        try:
            pin = pin_module.pin_from_binding(binding, root=self.repo_root)
        except G03Refused as exc:
            return self._publish(
                job=job, attempt=attempt, state=STATE_TERMINAL_FAILURE,
                payload={"failure_code": exc.code, "failure_detail": exc.detail,
                         "pinned_model": pin_module.binding_pin_identity(binding),
                         "execution_class": "NOT_EXECUTED"},
                caller="g03-inference-pin")
        except G03Unavailable as exc:
            return self._publish(
                job=job, attempt=attempt, state=STATE_UNAVAILABLE,
                payload={"unavailable_reason": exc.code, "unavailable_detail": exc.detail,
                         "pinned_model": pin_module.binding_pin_identity(binding),
                         "execution_class": "NOT_EXECUTED"},
                caller="g03-inference-pin")
        predictor = self._runtime_for(pin)
        if predictor is None:
            return self._publish(
                job=job, attempt=attempt, state=STATE_UNAVAILABLE,
                payload={"unavailable_reason": MODEL_RUNTIME_UNAVAILABLE,
                         "missing_modules": list(pin.missing_modules),
                         "registry_pin": pin.describe(),
                         "execution_class": "NOT_EXECUTED"},
                caller="g03-inference-unavailable")

        # The execution-time authorization runs BEFORE the model spends an execution: a
        # revoked capture may not even be predicted on.
        exclusion = None
        try:
            with authority_exclusion(db_path=self._authority_path(),
                                     timeout_s=self.exclusion_timeout_s, opener=self.opener,
                                     caller="g03-inference-pre-execution") as (exclusion,
                                                                              _excluded):
                self._revalidate_execution(job, attempt, exclusion, connection=_excluded)
                exclusion.note("pre-execution-authorization")
        finally:
            if exclusion is not None:
                self.last_exclusion = exclusion.describe()
                self.exclusion_records.append(self.last_exclusion)

        try:
            prediction = predictor.predict(image_bytes=image_bytes, pin=pin)
        except G03Refused as exc:
            # A refusal from the predictor is a refusal of THIS capture (unusable input, an
            # unapproved model, a boundary violation), not a degraded execution to retry:
            # publishing a result for it is exactly what must not happen.
            return self._publish(
                job=job, attempt=attempt, state=STATE_TERMINAL_FAILURE,
                payload={"failure_code": exc.code, "failure_detail": exc.detail},
                caller="g03-inference-refused")
        except G03Unavailable as exc:
            return self._publish(
                job=job, attempt=attempt, state=STATE_UNAVAILABLE,
                payload={"unavailable_reason": exc.code, "unavailable_detail": exc.detail,
                         "registry_pin": pin.describe() if pin else None,
                         "execution_class": "NOT_EXECUTED"},
                caller="g03-inference-unavailable")
        execution_class = getattr(predictor, "execution_class", "UNSPECIFIED")
        if self.require_actual_prediction and execution_class != EXECUTION_ACTUAL:
            # a control's predictor may not publish an operational result
            return self._publish(
                job=job, attempt=attempt, state=STATE_UNAVAILABLE,
                payload={"unavailable_reason": "SYNTHETIC_RESULT_NOT_PUBLISHABLE",
                         "execution_class": "NOT_EXECUTED",
                         "registry_pin": pin.describe() if pin else None},
                caller="g03-inference-unavailable")
        payload = self._result_payload(job=job, receipt=receipt, pin=pin,
                                       prediction=prediction, image_bytes=image_bytes,
                                       attempt=attempt, execution_class=execution_class)
        state = STATE_INCONCLUSIVE if prediction.get("inconclusive") else STATE_SUCCEEDED
        return self._publish(job=job, attempt=attempt, state=state, payload=payload,
                             caller="g03-inference-publication")

    def worker_pass(self, *, worker_id: str, limit: int = 8, lease_s: float = 60.0,
                    recover: bool = True, expired: bool = True) -> dict:
        """One worker cycle: recover what died, then claim what is claimable.

        GC-G03-S03 / CP02.3A. ``recover_missing_inference_jobs`` existed but only a control
        called it, so in the real lifecycle a receipt whose job insert never committed would
        sit durable and unexamined forever -- recovered by hand, or by nobody. A recovery
        mechanism that is not wired into the worker is a mechanism the worker does not have.

        The pass is ordered, not concurrent: expired leases first (they release claims), then
        missing jobs (they are new work), then the claims themselves. Both recovery steps are
        idempotent and derive identity rather than minting it, so a second pass adds nothing.
        """
        recovered_jobs = []
        if recover:
            recovered_jobs = self.recover_missing_inference_jobs()
        recovered_leases = self.store.recover_expired(moment=self.clock.utc()) if expired else []
        outcomes = self._drain_claimable(worker_id=worker_id, limit=limit, lease_s=lease_s)
        return {"worker_id": worker_id, "recovered_jobs": recovered_jobs,
                "recovered_leases": recovered_leases, "outcomes": outcomes,
                "published": sum(1 for outcome in outcomes
                                 if outcome.get("result_digest") is not None)}

    def drain(self, *, worker_id: str, limit: int = 8, lease_s: float = 60.0) -> list[dict]:
        """The claimable half of one worker cycle, kept for callers that already recovered."""
        return self._drain_claimable(worker_id=worker_id, limit=limit, lease_s=lease_s)

    def _drain_claimable(self, *, worker_id: str, limit: int, lease_s: float) -> list[dict]:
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
                           "inconclusive": bool(prediction.get("inconclusive")),
                           "confidence_unit": prediction.get("confidence_unit"),
                           "image_sha256": prediction.get("image_sha256")},
            # everything the model boundary returned about HOW the prediction was produced:
            # runtime identity, package/policy/class-map digests, the model's own release
            # classification and the explicit refusal to call it a qualification
            "prediction_provenance": {
                key: value for key, value in prediction.items()
                if key not in ("label", "confidence", "inconclusive", "confidence_unit",
                               "image_sha256")},
            "attribution": {"capture_id": job["capture_id"], "receipt_id": job["receipt_id"],
                            "inference_job_id": job["job_id"],
                            "attempt": attempt["attempt"],
                            "fencing_token": attempt["fencing_token"],
                            "worker_id": attempt["worker_id"],
                            "lease_id": attempt["lease_id"]},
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
    def _runtime_for(self, pin: RegistryPin):
        """Open (once) the runtime for exactly this pinned artifact set.

        The cache key carries the weights digest: a re-exported package with the same crop
        and version does not reuse a runtime that was opened for the old bytes.
        """
        if self.predictor is not None:
            return self.predictor
        if not pin.runtime_available:
            return None
        key = (pin.crop, pin.version, pin.weights_sha256)
        if key not in self._runtimes:
            try:
                from services.g03.model import ApprovedModelRuntime

                self._runtimes[key] = ApprovedModelRuntime.open(self.repo_root, crop=pin.crop)
            except (G03Unavailable, G03Refused):
                self._runtimes[key] = None
        return self._runtimes[key]

    def _model_context(self, crop: str | None = None, *, runtime: bool = True):
        """(pin, predictor): the approved runtime, a composed control predictor, or nothing.

        GC-G03-S02: the operational predictor is now the approved package executed by its own
        implementation (``ApprovedModelRuntime.open``), not a stub that always refuses. The
        unavailability path is preserved exactly: if the artifacts, the runtime or the
        correspondence checks fail, the outcome is a degraded state with the reason, never a
        label from somewhere else.
        """
        if not crop:
            # no crop, no pin: the caller asked for a model without saying for what
            return None, None
        crop_n = str(crop).strip().lower()
        if crop_n not in self._pins:
            try:
                from services.g03.model import load_approved_pin

                self._pins[crop_n] = load_approved_pin(self.repo_root, crop=crop_n)
            except (G03Refused, G03Unavailable):
                self._pins[crop_n] = None
        pin = self._pins[crop_n]
        if not runtime:
            # Ingest needs the PIN (it names the model in the job identity); it does not need
            # to open the runtime. Opening it there would mean every upload loaded the model.
            return pin, None
        if self.predictor is not None:
            return pin, self.predictor
        if pin is None or not pin.runtime_available:
            return pin, None
        if crop_n not in self._runtimes:
            try:
                self._runtimes[crop_n] = ApprovedModelRuntime.open(self.repo_root, crop=crop_n)
            except (G03Unavailable, G03Refused):
                self._runtimes[crop_n] = None
        return pin, self._runtimes[crop_n]

    # -- recovery ---------------------------------------------------------- #
    def recover_missing_inference_jobs(self) -> list[dict]:
        """Enqueue exactly one job for each receipt that has none, deterministically.

        GC-G03-S02. A process can die between the receipt commit and the job insert. The
        recovery is not a second scheduler: the job identity is DERIVED from the receipt
        identity by the same function ingest uses, and the insert is idempotent on that id, so
        two recoverers race to the same single row and a second run is a no-op.
        """
        recovered = []
        for receipt in self.store.receipts_without_jobs():
            identity = receipt["identity"]
            binding = self.store.crop_binding(receipt["capture_id"])
            # A recovered job names the model the capture's own binding pinned. An unbound
            # legacy capture recovers as "unavailable" and is never scored.
            pin, _predictor = self._model_context((binding or {}).get("crop"), runtime=False)
            job_id = inference_job_id(
                receipt_id=receipt["receipt_id"], capture_id=receipt["capture_id"],
                scope=identity["scope"], identity=identity,
                model_version=pin.version if pin else "unavailable")
            job = self.store.enqueue_inference(capture_id=receipt["capture_id"],
                                               receipt_id=receipt["receipt_id"],
                                               job_id=job_id, moment=self.clock.utc())
            recovered.append({"capture_id": receipt["capture_id"],
                              "receipt_id": receipt["receipt_id"],
                              "job_id": job["job_id"], "state": job["state"],
                              "derived_identity": job_id == job["job_id"]})
        return recovered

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
