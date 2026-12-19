"""The G02 camera capture-request contract (P6-facing, capture identities only).

This module does **not** implement G03. It implements the scheduler's side of the
interface Central asked for: a scoped, durable capture request with distinct capture and
inference identities, and an honest statement of whether a consumer exists.

Why a separate module: the camera dependency must be able to be *absent* without the
scheduler pretending otherwise, and without blocking other families. That is a property
worth being able to test on its own.
"""
from __future__ import annotations

import os

#: The installer-facing switch. It names an installed consumer module; nothing is
#: guessed from a file name, and an unset/blank value means "not installed".
CONSUMER_ENV = "AGRISENSE_G03_CAMERA_CONSUMER"

UNAVAILABLE = "UNAVAILABLE"
INSTALLED = "INSTALLED"


def consumer_state() -> str:
    """Is a G03 capture consumer installed for this scheduler?

    An explicitly named module that cannot be imported is NOT silently downgraded to
    "fine": it is reported as unavailable, which is what it is.
    """
    name = (os.environ.get(CONSUMER_ENV) or "").strip()
    if not name:
        return UNAVAILABLE
    import importlib.util
    try:
        return INSTALLED if importlib.util.find_spec(name) is not None else UNAVAILABLE
    except (ImportError, ValueError):
        return UNAVAILABLE


def capture_identity(job: dict) -> str:
    """The capture identity is server-owned and derived from the job, not the caller."""
    return f"capture:{job['job_id']}"


def inference_identity(job: dict) -> str:
    """Distinct from capture: one capture may later produce several inference requests."""
    return f"inference:{job['job_id']}"


def request_capture(*, store, job: dict, scope: dict, consumer_state: str, claim: dict,
                    now) -> dict:
    """Create the request under the job's claim: scope comes from the job, never the payload."""
    record = store.record_camera_request(
        job_id=job["job_id"], claim=claim, capture_identity=capture_identity(job),
        inference_identity=inference_identity(job),
        state="pending_consumer" if consumer_state == UNAVAILABLE else "issued",
        consumer_state=consumer_state,
        farm=job.get("farm"), plot=job.get("plot"),
        detail={"requested_by": "g02-scheduler",
                "consumer_env": CONSUMER_ENV}, now=now)
    return record
