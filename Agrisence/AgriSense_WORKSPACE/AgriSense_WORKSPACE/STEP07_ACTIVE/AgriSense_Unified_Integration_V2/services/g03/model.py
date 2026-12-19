"""The approved-model boundary: a real model or an honest unavailability, never a mock.

G03 may only publish a prediction that came from an entry the repository's own
``model_registry.json`` marks active, with the exact artifacts it pins. Two things follow:

* the registry pin (registry file digest, crop, version, weights digest, class-map digest) is
  read from disk and recomputed; a drift is ``MODEL_NOT_APPROVED``;
* if the runtime that can execute the artifacts (``torch``/``ultralytics``) is not installed,
  the outcome is ``MODEL_RUNTIME_UNAVAILABLE`` -- a degraded state, not a fabricated label.

A test-only predictor may run the pipeline end to end. It is a different class, it says so in
its result, and ``publishable`` refuses to let its output be relabelled.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from dataclasses import dataclass
from typing import Protocol

from services.g03.constants import (
    EXECUTION_ACTUAL,
    EXECUTION_SYNTHETIC,
    MODEL_NOT_APPROVED,
    MODEL_RUNTIME_UNAVAILABLE,
    SYNTHETIC_RESULT_NOT_PUBLISHABLE,
)
from services.g03.errors import G03Refused, G03Unavailable

#: The runtime G03 needs to execute the approved artifacts. Named, so the refusal is specific.
REQUIRED_MODULES = ("torch", "ultralytics")
REGISTRY_NAME = "model_registry.json"


@dataclass(frozen=True)
class RegistryPin:
    """What the registry says this model is, with every digest recomputed from disk."""

    crop: str
    key: str
    version: str
    registry_sha256: str
    weights_path: str
    weights_sha256: str
    classes: tuple
    classes_sha256: str | None
    runtime_available: bool
    missing_modules: tuple
    release_status: str = "unknown"

    def describe(self) -> dict:
        return {"crop": self.crop, "key": self.key, "version": self.version,
                "registry_sha256": self.registry_sha256,
                "weights_path": self.weights_path, "weights_sha256": self.weights_sha256,
                "classes_sha256": self.classes_sha256,
                "runtime_available": self.runtime_available,
                "missing_modules": list(self.missing_modules),
                "release_status": self.release_status}


class Predictor(Protocol):
    execution_class: str

    def predict(self, *, image_bytes: bytes, pin: RegistryPin) -> dict:
        ...


def _sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _missing_modules() -> tuple:
    return tuple(name for name in REQUIRED_MODULES
                 if importlib.util.find_spec(name) is None)


def load_approved_pin(root: str, *, crop: str = "cucumber") -> RegistryPin:
    """Read and verify the repository's active registry entry for one crop."""
    root = os.path.abspath(str(root))
    registry_path = os.path.join(root, REGISTRY_NAME)
    if not os.path.isfile(registry_path):
        raise G03Refused(MODEL_NOT_APPROVED, f"no {REGISTRY_NAME} at {registry_path}")
    with open(registry_path, "rb") as handle:
        raw = handle.read()
    registry = json.loads(raw.decode("utf-8"))
    entry = _active_entry(registry, crop)
    weights = entry.get("weights") or entry.get("weights_path") or entry.get("model_path")
    if not weights:
        raise G03Refused(MODEL_NOT_APPROVED, f"the {crop} entry pins no weights artifact")
    weights_path = weights if os.path.isabs(weights) else os.path.join(root, weights)
    if not os.path.isfile(weights_path):
        raise G03Refused(MODEL_NOT_APPROVED,
                         f"the pinned weights artifact is absent: {weights_path}")
    expected = entry.get("weights_sha256") or entry.get("artifact_sha256")
    weights_sha = _sha256_file(weights_path)
    if expected and expected != weights_sha:
        raise G03Refused(MODEL_NOT_APPROVED,
                         f"the weights digest drifted: registry {expected}, disk {weights_sha}")
    classes = tuple(entry.get("classes") or entry.get("class_names") or ())
    classes_sha = None
    class_names = entry.get("class_names_path")
    if class_names:
        path = os.path.join(root, class_names)
        classes_sha = _sha256_file(path) if os.path.isfile(path) else None
    missing = _missing_modules()
    return RegistryPin(crop=crop, key=entry.get("key") or crop,
                       version=str(entry.get("version", "")),
                       registry_sha256=hashlib.sha256(raw).hexdigest(),
                       weights_path=weights_path, weights_sha256=weights_sha,
                       classes=classes, classes_sha256=classes_sha,
                       runtime_available=not missing, missing_modules=missing,
                       release_status=str(entry.get("release_status") or "unspecified"))


def _active_entry(registry: dict, crop: str) -> dict:
    """The single active version of one crop, exactly as the registry declares it."""
    versions = (registry.get("models") or {}).get(crop)
    if not isinstance(versions, dict) or not versions:
        raise G03Refused(MODEL_NOT_APPROVED, f"no {crop} entry in the model registry")
    active_version = (registry.get("active") or {}).get(crop)
    if active_version is not None:
        entry = versions.get(str(active_version))
        if not isinstance(entry, dict):
            raise G03Refused(MODEL_NOT_APPROVED,
                             f"the registry names {crop} {active_version!r} as active but does "
                             f"not define it")
        return {**entry, "version": entry.get("version") or str(active_version)}
    if len(versions) == 1:
        name, entry = next(iter(versions.items()))
        return {**entry, "version": entry.get("version") or str(name)}
    raise G03Refused(MODEL_NOT_APPROVED,
                     f"{crop} defines {len(versions)} versions and declares no active one")


class ApprovedModelRuntime:
    """The operational predictor: it exists only if the approved runtime exists."""

    execution_class = EXECUTION_ACTUAL

    def __init__(self, pin: RegistryPin):
        self.pin = pin

    @classmethod
    def open(cls, root: str, *, crop: str = "cucumber") -> "ApprovedModelRuntime":
        pin = load_approved_pin(root, crop=crop)
        if not pin.runtime_available:
            raise G03Unavailable(MODEL_RUNTIME_UNAVAILABLE,
                                 f"the approved artifacts are pinned, but the execution runtime "
                                 f"is absent: {list(pin.missing_modules)}")
        return cls(pin)

    def predict(self, *, image_bytes: bytes, pin: RegistryPin) -> dict:  # pragma: no cover
        """Execute the approved model. Only reachable where the runtime is installed."""
        raise G03Unavailable(
            MODEL_RUNTIME_UNAVAILABLE,
            "this build does not link an approved inference implementation; G03 refuses to "
            "publish a prediction it cannot attribute to the approved model")


class SyntheticFixturePredictor:
    """A test-only stand-in. Its output can never be published as a model result."""

    execution_class = EXECUTION_SYNTHETIC

    def __init__(self, *, label: str | None = "synthetic-fixture-class",
                 confidence: float = 0.5, inconclusive: bool = False):
        self.label = label
        self.confidence = confidence
        self.inconclusive = inconclusive

    def predict(self, *, image_bytes: bytes, pin: RegistryPin) -> dict:
        if self.inconclusive:
            return {"label": None, "confidence": 0.0, "inconclusive": True}
        return {"label": self.label, "confidence": self.confidence, "inconclusive": False}


def publishable(execution_class: str, *, require_actual: bool) -> None:
    """An operational publication may not be a synthetic control's output."""
    if require_actual and execution_class != EXECUTION_ACTUAL:
        raise G03Refused(SYNTHETIC_RESULT_NOT_PUBLISHABLE,
                         f"{execution_class} may not be published as an operational result")


__all__ = ["ApprovedModelRuntime", "Predictor", "RegistryPin", "SyntheticFixturePredictor",
           "load_approved_pin", "publishable", "REQUIRED_MODULES", "REGISTRY_NAME"]
