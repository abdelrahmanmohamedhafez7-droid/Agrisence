"""CP01 -- the model replacement lifecycle, driven through the shipped registry and adapters.

Every step calls the shipped implementation:

* registration / preflight / activation / status  -> ``agrisense.model_lifecycle``
* manifest validation and artifact digests       -> ``agrisense.registry``
* routing and the client envelope                -> ``agrisense.adapters.predict``

The reviewed candidate is a local ``python_plugin_v1`` model -- the plugin adapter the repository
already supports -- so real routing executes in this environment without pretending that the
torch/ultralytics crops were exercised. The shipped v1 artifacts are *not* registered here and are
used only to demonstrate that an unavailable runtime is refused.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from services.g05.allocation import Allocation, sha256_file

CROP = "cucumber"
IMAGE_SIZE = (1200, 1000)

#: The reviewed fixture plugin. It is deliberately dull: it returns a declared class and confidence,
#: and it enforces its own declared image shape so a caller cannot hand it a differently shaped
#: array and still get a classification. It lives only inside an allocation.
PLUGIN_SOURCE = '''"""G05 reviewed fixture model (synthetic, not a scientific release)."""
CLASSES = {classes!r}
MODEL_VERSION = {version!r}
IMAGE_SIZE = {image_size!r}
PREDICTED_CLASS = {predicted_class!r}
CONFIDENCE = {confidence!r}


class FixtureAdapter:
    def __init__(self, entry):
        self.entry = entry
        self.calls = 0

    def predict(self, image):
        self.calls += 1
        size = tuple(getattr(image, "size", ()) or ())
        if size != IMAGE_SIZE:
            raise ValueError("input image shape does not match the declared preprocessing")
        return {{"status": "classified", "model_version": MODEL_VERSION,
                "predicted_class": PREDICTED_CLASS, "confidence": CONFIDENCE}}


def create_adapter(entry):
    return FixtureAdapter(entry)
'''


class ModelControlError(RuntimeError):
    pass


@dataclass
class ModelCandidate:
    allocation: Allocation
    key: str
    crop: str
    version: str
    classes: tuple[str, ...]
    spec_path: Path
    plugin_path: Path
    weights_path: Path
    #: filled by :func:`register`
    registered: dict | None = None
    history: list[dict] = field(default_factory=list)


def write_candidate(allocation: Allocation, *, key: str, version: str,
                    classes: tuple[str, ...] = ("healthy", "diseased"),
                    predicted_class: str = "healthy", confidence: float = 0.91,
                    crop: str = CROP, image_size: tuple[int, int] = IMAGE_SIZE,
                    weights: bytes = b"G05-reviewed-fixture-weights\n",
                    plugin_source: str | None = None,
                    plugin_dir: str | None = None) -> ModelCandidate:
    """Write a reviewed fixture candidate *inside* the allocation and its registration spec."""
    directory = plugin_dir or f"models/{crop}/{key}"
    plugin_path = allocation.write(
        f"{directory}/plugin.py",
        plugin_source if plugin_source is not None else PLUGIN_SOURCE.format(
            classes=list(classes), version=version, image_size=tuple(image_size),
            predicted_class=predicted_class, confidence=confidence))
    weights_path = allocation.write(f"{directory}/weights.bin", weights)
    spec = {
        "architecture": "g05_reviewed_plugin_fixture",
        "version": version,
        "classes": list(classes),
        "preprocessing": {"image_size": list(image_size), "resize": "none",
                          "normalisation": "fixture_identity"},
        "confidence_unit": "probability",
        "weights": f"{directory}/weights.bin",
        "implementation": f"{directory}/plugin.py",
        "adapter_type": "python_plugin_v1",
        "supported_crops": [crop],
        "release_status": "development_only_unvalidated",
    }
    spec_path = allocation.write(f"specs/{key}.json", json.dumps(spec, indent=2) + "\n")
    return ModelCandidate(allocation=allocation, key=key, crop=crop, version=version,
                          classes=classes, spec_path=spec_path, plugin_path=plugin_path,
                          weights_path=weights_path)


def _offline(operation: str, target: str):
    """The G05 campaign is an offline allocation harness; it declares that explicitly."""
    from services.g01.operational_authority import offline_maintenance

    return offline_maintenance(operation=operation, target=target,
                               reason="G05 campaign offline allocation (reviewed synthetic)")


def register(candidate: ModelCandidate) -> dict:
    from agrisense import model_lifecycle

    with _offline("model.register", f"{candidate.crop}/{candidate.key}") as grant:
        candidate.registered = model_lifecycle.register(candidate.crop, candidate.key,
                                                        candidate.spec_path, maintenance=grant)
    candidate.history.append({"operation": "register", "key": candidate.key,
                              "sha256": candidate.registered.get("weights_sha256")})
    return candidate.registered


def preflight(candidate: ModelCandidate) -> dict:
    from agrisense import model_lifecycle

    return model_lifecycle.preflight(candidate.crop, candidate.key)


def activate(candidate: ModelCandidate) -> dict:
    from agrisense import model_lifecycle

    with _offline("model.activate", f"{candidate.crop}/{candidate.key}") as grant:
        outcome = model_lifecycle.activate(candidate.crop, candidate.key, maintenance=grant)
    candidate.history.append({"operation": "activate", "key": candidate.key,
                              "active_after": outcome.get("active_after")})
    return outcome


def registered_entry(allocation: Allocation, key: str, crop: str = CROP) -> dict:
    data = allocation.read_json("model_registry.json")
    return data["models"][crop][key]


def active_key(allocation: Allocation, crop: str = CROP) -> str:
    return allocation.read_json("model_registry.json")["active"][crop]


def predict(*, crop: str = CROP, version: str | None = None, image=None) -> dict:
    """Route through the shipped adapter. ``version=None`` means "the active version"."""
    from agrisense import adapters as adapters_module
    from PIL import Image

    image = image or Image.new("RGB", IMAGE_SIZE, (91, 142, 86))
    return adapters_module.predict(crop, image, version=version)


def release_history(allocation: Allocation) -> list[dict]:
    path = allocation.path("MODEL_RELEASE_HISTORY.jsonl")
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def registry_digest(allocation: Allocation) -> str:
    return sha256_file(allocation.path("model_registry.json"))


def manifest(allocation: Allocation) -> dict:
    from agrisense import registry as registry_module

    with allocation.bound():
        return registry_module.manifest()


# --------------------------------------------------------------------------- #
# Negative controls
# --------------------------------------------------------------------------- #
def attempt_unavailable_runtime(crop: str = CROP, version: str = "v1") -> dict:
    """The shipped crop model cannot load here: its runtime is absent. Refusal, not a fallback.

    Call this **outside** :meth:`Allocation.bound`: it deliberately addresses the shipped lane root,
    where the shipped artifact bytes exist and the only thing missing is the execution runtime. Run
    it inside an allocation and it would prove only that an uncopied artifact is missing, which is a
    different (weaker) control.
    """
    from agrisense import model_lifecycle, registry as registry_module

    before = sha256_file(registry_module.REGISTRY_PATH)
    try:
        model_lifecycle.preflight(crop, version)
    except Exception as exc:                              # noqa: BLE001 - the refusal is the result
        return {"refused": True, "error_kind": type(exc).__name__, "detail": str(exc)[:300],
                "registry_unchanged": sha256_file(registry_module.REGISTRY_PATH) == before,
                "addressed": "shipped lane root (read-only)"}
    return {"refused": False, "error_kind": None, "detail": None,
            "registry_unchanged": sha256_file(registry_module.REGISTRY_PATH) == before,
            "addressed": "shipped lane root (read-only)"}


def attempt_registration_with_escaping_artifact(allocation: Allocation) -> dict:
    from agrisense import model_lifecycle

    spec = {
        "architecture": "g05_reviewed_plugin_fixture", "version": "g05-escape-1.0.0",
        "classes": ["healthy", "diseased"],
        "preprocessing": {"image_size": list(IMAGE_SIZE)},
        "confidence_unit": "probability",
        "weights": "models/cucumber/escape/../../escape.bin",
        "implementation": "models/cucumber/escape/plugin.py",
        "adapter_type": "python_plugin_v1",
    }
    path = allocation.write("specs/escape.json", json.dumps(spec, indent=2) + "\n")
    try:
        with _offline("model.register", f"{CROP}/g05-escape") as grant:
            model_lifecycle.register(CROP, "g05-escape", path, maintenance=grant)
    except Exception as exc:                              # noqa: BLE001
        return {"refused": True, "error_kind": type(exc).__name__, "detail": str(exc)[:200]}
    return {"refused": False, "error_kind": None, "detail": None}


def attempt_runtime_shape_mismatch(candidate: ModelCandidate, *, size=(640, 480)) -> dict:
    """A candidate that hard-codes its input shape must refuse a different one."""
    from PIL import Image

    try:
        predict(crop=candidate.crop, version=candidate.key,
                image=Image.new("RGB", size, (10, 20, 30)))
    except Exception as exc:                              # noqa: BLE001
        return {"refused": True, "error_kind": type(exc).__name__, "detail": str(exc)[:200]}
    return {"refused": False, "error_kind": None, "detail": None}


def attempt_out_of_contract_class(candidate: ModelCandidate, allocation: Allocation) -> dict:
    """A model that emits a label its own manifest does not declare is refused at the boundary."""
    from agrisense import adapters as adapters_module

    adapters_module.get_adapter.cache_clear()
    before = registry_digest(allocation)
    # A declared class set of one, an emitted class of another: the manifest is the contract.
    mismatched = write_candidate(allocation, key=f"{candidate.key}-classmismatch",
                                 version="g05-model-candidate-classmismatch-1.0.0",
                                 classes=("healthy",), predicted_class="diseased")
    try:
        from agrisense import model_lifecycle

        with _offline("model.register", f"{mismatched.crop}/{mismatched.key}") as grant:
            model_lifecycle.register(mismatched.crop, mismatched.key, mismatched.spec_path,
                                     maintenance=grant)
        model_lifecycle.preflight(mismatched.crop, mismatched.key)
    except Exception as exc:                              # noqa: BLE001
        return {"refused": True, "error_kind": type(exc).__name__, "detail": str(exc)[:200],
                "never_activated": active_key(allocation) == candidate.key,
                "active_preserved": registry_digest(allocation) != before}
    return {"refused": False, "error_kind": None, "detail": None,
            "never_activated": active_key(allocation) == candidate.key,
            "active_preserved": registry_digest(allocation) != before}


def attempt_corrupted_artifact(candidate: ModelCandidate, allocation: Allocation) -> dict:
    """Tamper with the bytes on disk: preflight must refuse and the manifest stays untouched."""
    before = registry_digest(allocation)
    original = candidate.weights_path.read_bytes()
    try:
        candidate.weights_path.write_bytes(original + b"tampered")
        try:
            from agrisense import model_lifecycle

            model_lifecycle.preflight(candidate.crop, candidate.key)
            return {"refused": False, "error_kind": None, "detail": None,
                    "registry_unchanged": registry_digest(allocation) == before}
        except Exception as exc:                          # noqa: BLE001
            return {"refused": True, "error_kind": type(exc).__name__,
                    "detail": str(exc)[:200],
                    "registry_unchanged": registry_digest(allocation) == before}
    finally:
        candidate.weights_path.write_bytes(original)


def attempt_duplicate_registration(candidate: ModelCandidate) -> dict:
    from agrisense import model_lifecycle

    try:
        with _offline("model.register", f"{candidate.crop}/{candidate.key}") as grant:
            model_lifecycle.register(candidate.crop, candidate.key, candidate.spec_path,
                                     maintenance=grant)
    except Exception as exc:                              # noqa: BLE001
        return {"refused": True, "error_kind": type(exc).__name__, "detail": str(exc)[:200]}
    return {"refused": False, "error_kind": None, "detail": None}


def attempt_removal_of_referenced_artifact(candidate: ModelCandidate,
                                          allocation: Allocation) -> dict:
    """The model lifecycle exposes no removal path at all; deleting the artifact must break it.

    The control is therefore two-sided: there is no API that could delete a referenced version, and
    removing the bytes out of band is detected by digest verification rather than silently ignored.
    """
    from agrisense import model_lifecycle

    api = [name for name in dir(model_lifecycle)
           if name.lower() in ("remove", "delete", "unregister", "retire")]
    weights = candidate.weights_path
    original = weights.read_bytes()
    try:
        weights.unlink()
        try:
            model_lifecycle.preflight(candidate.crop, candidate.key)
            missing_refused, missing_detail = False, None
        except Exception as exc:                          # noqa: BLE001
            missing_refused, missing_detail = True, str(exc)[:200]
    finally:
        weights.write_bytes(original)
    return {"lifecycle_exposes_removal_api": bool(api), "removal_api_names": sorted(api),
            "artifact_removal_refused": missing_refused, "detail": missing_detail,
            "artifact_restored_sha256": sha256_file(weights)}


# --------------------------------------------------------------------------- #
# CP01 campaign
# --------------------------------------------------------------------------- #
def run_cp01(base) -> dict:
    """Execute the model replacement controls on one allocation and return the record.

    The result distinguishes what was *executed* against the shipped lifecycle (with reviewed
    synthetic candidates) from what the environment blocked (the shipped torch/ultralytics crops).
    """
    from pathlib import Path

    allocation = Allocation.create(Path(base) / "cp01")
    controls: dict[str, dict] = {}
    # The shipped-runtime control addresses the real lane root on purpose: the artifact bytes are
    # present there, so the probe distinguishes "the runtime cannot execute this artifact" from
    # "the artifact is missing". The label is DERIVED from the probe, never asserted: on a host
    # with the qualified runtime the honest record is that the shipped model executed, not that
    # the environment blocked it (S02-R1 CP02).
    _shipped = attempt_unavailable_runtime()
    controls["shipped_runtime_unavailable"] = {
        "result": "environment-blocked" if _shipped["refused"] else "executed-passed", **_shipped}
    with allocation.bound():
        before_manifest = manifest(allocation)
        before_active = active_key(allocation)
        before_registry = registry_digest(allocation)

        controls["registration_rejects_escaping_artifact"] = {
            "result": "executed-synthetic-scope",
            **attempt_registration_with_escaping_artifact(allocation)}

        candidate = write_candidate(allocation, key="g05-cand-1",
                                    version="g05-model-candidate-1.0.0",
                                    predicted_class="healthy", confidence=0.91)
        registered = register(candidate)
        controls["registration"] = {
            "result": "executed-synthetic-scope",
            "key": candidate.key, "version": registered["version"],
            "weights_sha256": registered["weights_sha256"],
            "implementation_sha256": registered["implementation_sha256"],
            "release_status": registered["release_status"],
            "active_unchanged": active_key(allocation) == before_active,
        }
        controls["duplicate_registration_refused"] = {
            "result": "executed-synthetic-scope", **attempt_duplicate_registration(candidate)}

        preflighted = preflight(candidate)
        controls["preflight"] = {
            "result": "executed-synthetic-scope",
            "status": preflighted["status"],
            "scientific_accuracy_checked": preflighted["scientific_accuracy_checked"],
            "sample_prediction_status": preflighted["sample_prediction_status"],
            "active_unchanged": active_key(allocation) == before_active,
        }

        controls["shape_contract_refused"] = {
            "result": "executed-synthetic-scope",
            **attempt_runtime_shape_mismatch(candidate)}
        controls["out_of_contract_class_refused"] = {
            "result": "executed-synthetic-scope",
            **attempt_out_of_contract_class(candidate, allocation)}
        controls["corrupted_artifact_refused"] = {
            "result": "executed-synthetic-scope",
            **attempt_corrupted_artifact(candidate, allocation)}

        activated = activate(candidate)
        routed = predict()
        controls["activation"] = {
            "result": "executed-synthetic-scope",
            "status": activated["status"], "active_after": activated["active_after"],
            "restart_required": activated["restart_required"],
            "routed_registry_key": routed["model_registry_key"],
            "routed_model_version": routed["model_version"],
            "routed_class": routed["predicted_class"],
        }
        envelope_keys = sorted(routed)

        second = write_candidate(allocation, key="g05-cand-2",
                                 version="g05-model-candidate-2.0.0",
                                 predicted_class="diseased", confidence=0.55)
        register(second)
        activate(second)
        routed_second = predict()
        rolled_back = activate(candidate)                 # explicit rollback to an immutable version
        routed_rollback = predict()
        controls["rollback"] = {
            "result": "executed-synthetic-scope",
            "second_active_routed": routed_second["model_registry_key"],
            "second_class": routed_second["predicted_class"],
            "active_after_rollback": rolled_back["active_after"],
            "routed_after_rollback": routed_rollback["model_registry_key"],
            "class_after_rollback": routed_rollback["predicted_class"],
            "envelope_keys_identical": sorted(routed_rollback) == envelope_keys,
            "history_operations": [entry["operation"] for entry in release_history(allocation)],
            "recovery_snapshot_present": allocation.path(
                "model_registry.json.before_last_release.bak").is_file(),
        }
        controls["removal_of_referenced_artifact"] = {
            "result": "executed-synthetic-scope",
            **attempt_removal_of_referenced_artifact(candidate, allocation)}

        after_manifest = manifest(allocation)
        after_registry = registry_digest(allocation)

    untouched = allocation.verify_source_untouched()
    result = {
        "artifact_version": "g05-cp01/1",
        "allocation": str(allocation.root),
        "crop": CROP,
        "before": {"active": before_active, "registry_sha256": before_registry,
                   "models": sorted(before_manifest["models"][CROP])},
        "after": {"active": active_key(allocation), "registry_sha256": after_registry,
                  "models": sorted(after_manifest["models"][CROP])},
        "envelope_keys": envelope_keys,
        "controls": controls,
        "source_untouched": untouched,
        "scientific_release_promoted": False,
        "shipped_registry_modified": not untouched["untouched"],
    }
    passed = [name for name, control in controls.items()
              if control["result"] in ("executed-synthetic-scope", "executed-passed")
              and not any(control.get(flag) is False for flag in
                          ("refused", "active_unchanged", "registry_unchanged",
                           "envelope_keys_identical"))]
    result["controls_executed"] = passed
    result["controls_blocked"] = [name for name, control in controls.items()
                                  if control["result"] == "environment-blocked"]
    return result
