"""GC-G03-S01 — the camera lifecycle owner (bounded, first checkpoint).

G03 owns exactly one thing that G02 deliberately does not: what happens to a *durable pending
camera request*. G02 records the request, its five-field ``CaptureBinding`` and an explicit
"nothing downstream has happened" detail block, then stops. G03 is the consumer that may turn
such a request into a stored image, a durable receipt and an inference job.

The three authorities stay separated, because collapsing them is how this class of system
fabricates evidence:

* **authority** — G01 sessions/memberships, re-derived at G03 *execution* time, never trusted
  from the request;
* **admission** — the G02 durable camera request and its binding, read read-only. G03 never
  writes the scheduler store and never promotes a request on G02's behalf;
* **evidence** — G03's own protected byte store, durable receipts and inference results, each
  written inside a transaction that revalidates admission first.

Nothing here claims physical capture, a diagnosis, a delivered event, retention deletion or
actuation. The approved disease models are *not* executable in this environment (no torch /
ultralytics), so the honest model outcome is ``UNAVAILABLE_OR_DEGRADED``; a test-only predictor
may run the pipeline, and every result it produces is labelled ``SYNTHETIC_FIXTURE_CONTROL``.
"""
from __future__ import annotations

from services.g03.constants import (
    CAPTURE_BINDING_FIELDS,
    CONTRACT_VERSION,
    G03_STARTED,
    INFERENCE_STATES,
    RECEIPT_IDENTITY_FIELDS,
    TERMINAL_STATES,
)
from services.g03.errors import G03Refused, G03Unavailable
from services.g03.lifecycle import CameraLifecycle

__all__ = ["CameraLifecycle", "G03Refused", "G03Unavailable", "CAPTURE_BINDING_FIELDS",
           "CONTRACT_VERSION", "G03_STARTED", "INFERENCE_STATES", "RECEIPT_IDENTITY_FIELDS",
           "TERMINAL_STATES"]
