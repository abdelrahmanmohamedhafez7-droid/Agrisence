"""The G02 camera capture-request contract (P6-facing, capture identities only).

This module does **not** implement G03. It implements the scheduler's side of the pinned
P6 interface: a scoped, durable capture request with distinct capture and inference
identities, and an honest statement of whether a consumer exists.

Central's S02 finding, and what replaced it:

* readiness used to be "a module name imports". ``json`` imports. That was a fabricated
  readiness claim, and it is gone: the consumer is verified against the *pinned P6 commit*
  read from the Git object database (``services.g02.camera_contract``), and an arbitrary
  importable module is refused by name.
* a request identity was random per call, so a repeated occurrence could create a second
  request. The identity is now derived from the job and its capture identity, which makes
  creation idempotent by primary key.
* G03 is unstarted, so the only truthful outcome is ``pending_consumer`` with
  ``consumer_state=UNAVAILABLE``. No image, receipt or inference is ever fabricated.
"""
from __future__ import annotations

import hashlib

from services.g02 import camera_contract

CONSUMER_ENV = camera_contract.CONSUMER_ENV
UNAVAILABLE = camera_contract.UNAVAILABLE
CONTRACT_VERSION = camera_contract.CONTRACT_VERSION


def consumer_state(*, store=None) -> str:
    """``INSTALLED`` only when a real G03 consumer exists. It does not in this milestone."""
    state = camera_contract.consumer_state(store=store)
    return state["state"]


def consumer_report(*, store=None) -> dict:
    """The full, honest report: pin verification, refusal of an arbitrary module, reason."""
    return camera_contract.consumer_state(store=store)


def capture_identity(job: dict) -> str:
    """The capture identity is server-owned and derived from the job, not the caller."""
    return f"capture:{job['job_id']}"


def inference_identity(job: dict) -> str:
    """Distinct from capture: one capture may later produce several inference requests."""
    return f"inference:{job['job_id']}"


def request_identity(job: dict) -> str:
    """Stable request identity: the same occurrence can never mint a second request."""
    material = f"{CONTRACT_VERSION}|{job['job_id']}|{capture_identity(job)}"
    return "cam-" + hashlib.sha256(material.encode("utf-8")).hexdigest()[:20]


def request_capture(*, store, job: dict, scope: dict, consumer_state: str, claim: dict,
                    now, connection=None) -> dict:
    """Create the request under the job's claim: scope comes from the job, never the premise.

    The stored detail carries the contract version, the verified pin (or the exact reason it
    could not be verified) and the capture binding the pinned interface defines — so a
    consumer reading the row knows precisely which contract produced it.
    """
    report = camera_contract.consumer_state()
    binding = camera_contract.capture_binding(
        job, lease_expires_at=claim.get("lease_expires_at_utc") or "", now=now)
    detail = {
        "requested_by": "g02-scheduler",
        "contract_version": CONTRACT_VERSION,
        "consumer_env": CONSUMER_ENV,
        "consumer_report": report,
        "capture_binding": binding,
        # an explicit statement that nothing downstream has happened yet
        "image_state": "NONE",
        "inference_state": "NONE",
        "delivery": "NOT_AUTHORIZED",
        "g03_started": camera_contract.G03_STARTED,
    }
    record = store.record_camera_request(
        job_id=job["job_id"], claim=claim, capture_identity=capture_identity(job),
        inference_identity=inference_identity(job),
        state="pending_consumer" if consumer_state == UNAVAILABLE else "issued",
        consumer_state=consumer_state,
        detail=detail, request_id=request_identity(job), now=now, connection=connection)
    return record


def reconcile(*, store) -> dict:
    """Report what the durable requests actually say. Idempotent, and it changes nothing.

    Reconciliation here is a *read*: a pending request stays pending until a consumer
    writes a receipt, and no part of the scheduler may promote one on its own.
    """
    rows = store.camera_requests()
    return {"requests": len(rows),
            "pending": sum(1 for row in rows if row.get("state") == "pending_consumer"),
            "consumed": sum(1 for row in rows if row.get("state") not in
                            ("pending_consumer", "issued")),
            "consumer_states": sorted({row.get("consumer_state") for row in rows})}
