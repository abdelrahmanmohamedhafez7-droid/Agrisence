"""UX-CP05 P0-1: execute the pin a capture recorded, never the model that is current now.

Central's finding, restated exactly: a capture's crop binding records the model version and
the artifact digests that were approved when the frame arrived, but ``run_inference`` then
called ``_model_context(crop)`` and took whatever the registry says *today*. If the registry
had moved on — a new version, a re-exported package, a different class map — the frame would
have been scored by an artifact that the receipt never named, and its published result would
have claimed the pinned version.

This module closes that by making the stored binding the *input* to execution:

* :func:`pin_from_binding` reads the pin out of the binding, then re-derives the pin from
  disk and compares **version, weights digest, class-map digest and registry digest**. Any
  disagreement is ``MODEL_PIN_DRIFT`` — a refusal, not a silent re-resolution;
* a binding without the digests is ``MODEL_PIN_INCOMPLETE``: a pin that cannot be verified
  is not a pin;
* if the artifacts verify but the runtime is not installed, it is
  ``MODEL_RUNTIME_UNAVAILABLE`` — the same honest degraded state as before, still with no
  label.

Nothing here executes anything; the runtime is opened by the lifecycle against the pin this
module verified.
"""
from __future__ import annotations

from services.g03.constants import (
    MODEL_NOT_APPROVED,
    MODEL_PIN_DRIFT,
    MODEL_PIN_INCOMPLETE,
    MODEL_RUNTIME_UNAVAILABLE,
)
from services.g03.errors import G03Refused, G03Unavailable
from services.g03.model import RegistryPin, load_approved_pin

#: The fields a binding must carry before it may authorize an execution.
REQUIRED_PIN_FIELDS = ("crop", "version", "weights_sha256", "registry_sha256")


def stored_pin(binding: dict | None) -> dict:
    """The model block a binding recorded, or a refusal naming what is missing."""
    model = (binding or {}).get("model") or {}
    missing = [field for field in REQUIRED_PIN_FIELDS if not model.get(field)]
    if missing:
        raise G03Refused(
            MODEL_PIN_INCOMPLETE,
            f"the capture's crop binding names no executable model: missing "
            f"{', '.join(missing)}. A capture that cannot name its model is not scored.")
    return model


def pin_from_binding(binding: dict | None, *, root: str) -> RegistryPin:
    """Verify the recorded pin against the artifacts on disk and return the executable pin.

    Refusals are specific because the operator's next act differs:

    * ``MODEL_PIN_INCOMPLETE`` — the receipt predates a verifiable pin; nothing to run;
    * ``MODEL_PIN_DRIFT`` — the registry moved; re-approving the new artifact is a decision,
      not something a retry should make quietly;
    * ``MODEL_RUNTIME_UNAVAILABLE`` — the pin verifies but this host cannot run it.
    """
    recorded = stored_pin(binding)
    crop = str(recorded.get("crop") or "").strip().lower()
    try:
        current = load_approved_pin(root, crop=crop)
    except G03Unavailable:
        raise
    except G03Refused as exc:
        # The registry no longer pins this crop at all: that is drift, not a different model.
        raise G03Refused(
            MODEL_PIN_DRIFT,
            f"the capture's pin cannot be verified: {exc.detail if hasattr(exc, 'detail') else exc}"
        ) from None

    differences = []
    if str(current.version) != str(recorded.get("version")):
        differences.append(f"version recorded {recorded.get('version')!r}, "
                           f"registry {current.version!r}")
    if str(current.weights_sha256) != str(recorded.get("weights_sha256")):
        differences.append("weights digest differs")
    recorded_classes = recorded.get("classes_sha256")
    if recorded_classes and str(current.classes_sha256 or "") != str(recorded_classes):
        differences.append("class-map digest differs")
    recorded_registry = recorded.get("registry_sha256")
    if recorded_registry and str(current.registry_sha256) != str(recorded_registry):
        differences.append("registry digest differs")
    if differences:
        raise G03Refused(
            MODEL_PIN_DRIFT,
            f"the model this capture pinned is not the model the registry now pins "
            f"({'; '.join(differences)}). The capture is not scored by a model it did not "
            f"name; re-approving the new artifact is a separate decision.")

    if not current.runtime_available:
        raise G03Unavailable(
            MODEL_RUNTIME_UNAVAILABLE,
            f"the pinned artifacts verify but the runtime is absent "
            f"(missing: {', '.join(current.missing_modules) or 'unknown'})")
    return current


def pin_identity(pin: RegistryPin) -> dict:
    """The immutable facts an execution must be attributable to."""
    return {"crop": pin.crop, "version": pin.version,
            "weights_sha256": pin.weights_sha256,
            "registry_sha256": pin.registry_sha256,
            "classes_sha256": pin.classes_sha256}


def binding_pin_identity(binding: dict | None) -> dict:
    model = (binding or {}).get("model") or {}
    return {key: model.get(key) for key in
            ("crop", "version", "weights_sha256", "registry_sha256", "classes_sha256")}


def same_pin(binding: dict | None, pin: RegistryPin) -> bool:
    """Is this execution the artifact the capture named? Digests, not version strings."""
    return binding_pin_identity(binding) == pin_identity(pin)


__all__ = ["REQUIRED_PIN_FIELDS", "binding_pin_identity", "pin_from_binding", "pin_identity",
           "same_pin", "stored_pin", "MODEL_NOT_APPROVED"]
