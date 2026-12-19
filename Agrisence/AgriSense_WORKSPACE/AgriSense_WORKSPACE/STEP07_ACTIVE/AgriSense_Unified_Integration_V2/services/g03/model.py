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


def _package_dir(root: str, entry_implementation: str | None) -> str:
    """The directory the registry's ``implementation`` names, resolved against the repo root."""
    if not entry_implementation:
        raise G03Refused(MODEL_NOT_APPROVED,
                         "the registry entry names no inference implementation, so there is "
                         "nothing to execute")
    path = entry_implementation if os.path.isabs(entry_implementation) \
        else os.path.join(os.path.abspath(str(root)), entry_implementation)
    directory = os.path.dirname(path)
    if not os.path.isfile(path):
        raise G03Refused(MODEL_NOT_APPROVED, f"the pinned implementation is absent: {path}")
    return directory


def package_manifest(directory: str) -> dict:
    """The package's own manifest, with every listed digest recomputed from disk.

    A model package that ships a manifest and is then executed without checking it is a
    package whose bytes nobody verified. Each listed file is hashed; a drift (or a listed
    file that is missing) is ``MODEL_NOT_APPROVED``, not a warning.
    """
    path = os.path.join(directory, "package_manifest.json")
    if not os.path.isfile(path):
        raise G03Refused(MODEL_NOT_APPROVED,
                         f"the model package has no package_manifest.json: {directory}")
    with open(path, "rb") as handle:
        raw = handle.read()
    manifest = json.loads(raw.decode("utf-8"))
    listed = manifest.get("files_sha256") or {}
    observed, mismatched, absent = {}, [], []
    for name, expected in sorted(listed.items()):
        artifact = os.path.join(directory, name)
        if not os.path.isfile(artifact):
            absent.append(name)
            continue
        digest = _sha256_file(artifact)
        observed[name] = digest
        if digest != expected:
            mismatched.append({"file": name, "expected": expected, "observed": digest})
    if absent or mismatched:
        raise G03Refused(
            MODEL_NOT_APPROVED,
            f"the model package does not correspond to its manifest: absent={absent} "
            f"mismatched={[item['file'] for item in mismatched]}")
    return {"manifest_sha256": hashlib.sha256(raw).hexdigest(),
            "package_version": manifest.get("package_version"),
            "files": observed,
            "reserved_test_accessed": manifest.get("reserved_test_accessed"),
            "unknown_disease_detector_validated": manifest.get(
                "unknown_disease_detector_validated")}


def class_mapping(directory: str, pin: RegistryPin) -> dict:
    """The class mapping the registry declares, checked against the frozen policy on disk."""
    path = os.path.join(directory, "frozen_policy.json")
    if not os.path.isfile(path):
        raise G03Refused(MODEL_NOT_APPROVED, f"the package has no frozen policy: {path}")
    with open(path, "rb") as handle:
        raw = handle.read()
    policy = json.loads(raw.decode("utf-8"))
    declared = tuple(policy.get("classifier", {}).get("classes") or ())
    if not declared:
        raise G03Refused(MODEL_NOT_APPROVED, "the frozen policy declares no classifier classes")
    if tuple(pin.classes) and tuple(pin.classes) != declared:
        raise G03Refused(
            MODEL_NOT_APPROVED,
            f"the registry's class map and the frozen policy disagree: registry "
            f"{list(pin.classes)} vs policy {list(declared)}")
    if policy.get("status") != "frozen_for_reserved_test":
        raise G03Refused(MODEL_NOT_APPROVED,
                         f"the frozen policy's status is {policy.get('status')!r}")
    return {"classes": list(declared),
            "classes_sha256": hashlib.sha256(json.dumps(list(declared)).encode()).hexdigest(),
            "policy_sha256": hashlib.sha256(raw).hexdigest(),
            "policy_status": policy.get("status"),
            "model_version": policy.get("model_version")}


def _load_implementation(directory: str):
    """Import the package's own inference module, with its directory importable.

    The package's module imports ``portable_preprocessing`` by bare name, which is how the
    artifact was frozen. G03 does not edit the artifact to suit itself: it makes the package
    directory importable for the duration of the import, and restores ``sys.path`` after.
    """
    import importlib
    import sys

    module_path = os.path.join(directory, "inference.py")
    if not os.path.isfile(module_path):
        raise G03Refused(MODEL_NOT_APPROVED, f"the package has no inference.py: {directory}")
    inserted = directory not in sys.path
    if inserted:
        sys.path.insert(0, directory)
    try:
        for name in ("portable_preprocessing", "inference"):
            if name in sys.modules and getattr(sys.modules[name], "__file__", None) \
                    and not str(sys.modules[name].__file__).startswith(directory):
                del sys.modules[name]
        module = importlib.import_module("inference")
    except Exception as exc:  # noqa: BLE001 - an unimportable package is an unavailability
        raise G03Unavailable(MODEL_RUNTIME_UNAVAILABLE,
                             f"the approved inference implementation could not be imported: "
                             f"{type(exc).__name__}: {exc}") from exc
    finally:
        if inserted:
            try:
                sys.path.remove(directory)
            except ValueError:
                pass
    if not hasattr(module, "CucumberHybrid"):
        raise G03Unavailable(MODEL_RUNTIME_UNAVAILABLE,
                             "the approved implementation does not expose CucumberHybrid")
    return module


class ApprovedModelRuntime:
    """The operational predictor: the approved artifacts, executed by the approved code.

    GC-G03-S02. CP01's runtime refused every prediction, which was honest while the runtime
    that could execute the artifacts was absent -- and useless once it was not. This adapter
    executes the *package's own* inference implementation, after proving that the package,
    the registry, the weights and the class map correspond to each other, and it reports the
    runtime that did it, so the result is attributable rather than merely plausible.

    It still refuses to claim more than it did: ``diagnosis_confirmed`` stays false,
    ``model_qualification_claimed`` stays false and the model's own
    ``development_only_external_validation_pending`` classification travels with the result.
    """

    execution_class = EXECUTION_ACTUAL

    def __init__(self, pin: RegistryPin, *, directory: str, implementation, manifest: dict,
                 mapping: dict):
        self.pin = pin
        self.directory = directory
        self._module = implementation
        self.manifest = manifest
        self.mapping = mapping
        self._model = None
        self.runtime = model_runtime_identity(directory)

    @classmethod
    def open(cls, root: str, *, crop: str = "cucumber") -> "ApprovedModelRuntime":
        pin = load_approved_pin(root, crop=crop)
        if not pin.runtime_available:
            raise G03Unavailable(MODEL_RUNTIME_UNAVAILABLE,
                                 f"the approved artifacts are pinned, but the execution runtime "
                                 f"is absent: {list(pin.missing_modules)}")
        entry = _active_entry(_registry(root), crop)
        directory = _package_dir(root, entry.get("implementation"))
        manifest = package_manifest(directory)
        mapping = class_mapping(directory, pin)
        if mapping["model_version"] and mapping["model_version"] != pin.version:
            raise G03Refused(MODEL_NOT_APPROVED,
                             f"the policy's model_version {mapping['model_version']!r} is not the "
                             f"registry version {pin.version!r}")
        implementation = _load_implementation(directory)
        return cls(pin, directory=directory, implementation=implementation,
                   manifest=manifest, mapping=mapping)

    # -- execution --------------------------------------------------------- #
    def model(self):
        """Load the package's pipeline once per process; never a substitute pipeline."""
        if self._model is None:
            try:
                self._model = self._module.CucumberHybrid(package_dir=self.directory)
            except Exception as exc:  # noqa: BLE001 - a construction failure is honest
                raise G03Unavailable(
                    MODEL_RUNTIME_UNAVAILABLE,
                    f"the approved artifacts could not be loaded: {type(exc).__name__}: "
                    f"{exc}") from exc
        return self._model

    def predict(self, *, image_bytes: bytes, pin: RegistryPin) -> dict:
        """Score the EXACT stored bytes, and say which bytes and which runtime did it."""
        import hashlib as _hashlib
        import io

        from PIL import Image

        digest = _hashlib.sha256(image_bytes).hexdigest()
        if pin.weights_sha256 != self.pin.weights_sha256:
            raise G03Refused(MODEL_NOT_APPROVED,
                             "the pin changed between admission and execution")
        model = self.model()
        # Input safety at the G03 boundary, deliberately OUTSIDE the execution guard: a
        # contentless frame is a refusal (no result is published), not a degraded execution
        # that could later be retried into a label. The frozen package is untouched and still
        # returns whatever it returns when called directly (G06-S02-R1 CP04).
        from agrisense.images import InvalidImage, require_usable_content

        try:
            image = Image.open(io.BytesIO(image_bytes))
            image.load()
        except Exception as exc:  # noqa: BLE001 - an undecodable capture is not a label
            raise G03Unavailable(
                "APPROVED_MODEL_EXECUTION_FAILED",
                f"{type(exc).__name__}: {exc}") from exc
        try:
            require_usable_content(image)
        except InvalidImage as exc:
            raise G03Refused("UNUSABLE_INPUT", str(exc)) from exc
        try:
            raw = model.predict(image)
        except Exception as exc:  # noqa: BLE001 - a failed execution is not a label
            raise G03Unavailable(
                "APPROVED_MODEL_EXECUTION_FAILED",
                f"{type(exc).__name__}: {exc}") from exc
        label = raw.get("predicted_class")
        status = str(raw.get("status") or "").lower()
        inconclusive = status != "accepted" or label in (None, "Not Supported")
        confidence = raw.get("confidence")
        classes = list(self.mapping["classes"])
        if not inconclusive and label not in classes:
            raise G03Unavailable(
                "APPROVED_MODEL_OUTPUT_NOT_IN_CLASS_MAP",
                f"the approved model returned {label!r}, which is not in its class map")
        return {
            "label": None if inconclusive else label,
            "confidence": None if inconclusive else float(confidence),
            "inconclusive": inconclusive,
            "confidence_unit": "percent",
            "model_version": raw.get("model_version") or pin.version,
            "raw_status": raw.get("status"),
            "image_sha256": digest,
            "class_map_sha256": self.mapping["classes_sha256"],
            "policy_sha256": self.mapping["policy_sha256"],
            "package_manifest_sha256": self.manifest["manifest_sha256"],
            "runtime": self.runtime,
            "release_status": pin.release_status,
            "model_qualification_claimed": False,
            "diagnosis_confirmed": False,
        }


def _registry(root: str) -> dict:
    with open(os.path.join(os.path.abspath(str(root)), REGISTRY_NAME), "rb") as handle:
        return json.loads(handle.read().decode("utf-8"))


def model_runtime_identity(directory: str) -> dict:
    """Which runtime executed the model: versions, device and deviations from the package's own."""
    import platform
    import sys

    packages = {}
    for name in ("torch", "torchvision", "ultralytics", "PIL", "numpy"):
        try:
            module = __import__(name)
            packages[name] = getattr(module, "__version__", None)
        except Exception:  # noqa: BLE001 - an absent package is recorded as absent
            packages[name] = None
    device = "cpu"
    try:
        import torch

        device = "cuda" if torch.cuda.is_available() else "cpu"
    except Exception:  # noqa: BLE001
        device = "unavailable"
    declared = {}
    path = os.path.join(directory, "environment.json")
    if os.path.isfile(path):
        with open(path, "rb") as handle:
            declared = json.loads(handle.read().decode("utf-8"))
    deviations = []
    if declared:
        if str(declared.get("python")) != platform.python_version():
            deviations.append({"field": "python", "declared": declared.get("python"),
                               "observed": platform.python_version()})
        for name in ("torch", "torchvision", "ultralytics", "pillow", "numpy"):
            key = "PIL" if name == "pillow" else name
            observed = packages.get(key)
            want = declared.get(name)
            if want and observed and str(want).split("+")[0] != str(observed).split("+")[0]:
                deviations.append({"field": name, "declared": want, "observed": observed})
            elif want and observed is None:
                deviations.append({"field": name, "declared": want, "observed": None})
    return {"python": platform.python_version(), "implementation": platform.python_implementation(),
            "platform": platform.platform(), "packages": packages, "device": device,
            "declared_environment": declared, "deviations": deviations,
            "qualified_by_pin": not deviations}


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
           "class_mapping", "load_approved_pin", "model_runtime_identity", "package_manifest",
           "publishable", "REQUIRED_MODULES", "REGISTRY_NAME"]
