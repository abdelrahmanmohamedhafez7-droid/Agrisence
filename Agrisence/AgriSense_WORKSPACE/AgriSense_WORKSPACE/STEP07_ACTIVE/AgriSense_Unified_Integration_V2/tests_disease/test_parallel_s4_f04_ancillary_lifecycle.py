"""A2-CP02-R1 / A2-R03 — S4-F04 ancillary artifact identity, warm cache,
lifecycle activation/routing/rollback and bounded concurrency (disease side).

Scope labels used in test names/docstrings:
  - F04_*  : review-hypothesis evidence (cache/identity semantics)
  - MOD01_*: canonical V4 MOD-01 sub-obligations (registration/digest rejection)
  - MOD02_*: canonical V4 MOD-02 sub-obligations (activation/routing/rollback)
  - MOD07_*: canonical V4 MOD-07 sub-obligations (removal refusal / fail-closed)
  - MOD09_*: canonical V4 MOD-09 sub-obligations (bounded version consistency)
  - MOD12_*: canonical V4 MOD-12 sub-obligations (stable snapshot)
  - OBL_*  : descriptive disease-side obligations that do NOT establish a
             complete canonical MOD requirement by themselves

All registry/model activity runs in tmp sandboxes with verified copies of the
real protected artifacts; originals are never written. Real frozen inference
is labeled REAL_*; plugin-candidate mechanics are labeled PLUGIN_*.
"""
from __future__ import annotations

import torch  # noqa: F401  (must precede any tensorflow import)

import copy
import json
import threading

import pytest
from PIL import Image

import agrisense.adapters as adapters
import agrisense.model_lifecycle as life
import agrisense.registry as registry
from agrisense.adapters import get_adapter, predict
from agrisense.model_lifecycle import ReleaseError, activate, preflight, register
from fastapi.testclient import TestClient

from agrisense.api import app as disease_app

# Plugin adapter source for CONTROLLED activation-mechanics candidates
# (never scientific inference; model file intentionally absent).
PLUGIN_ADAPTER_SRC = """\
from pathlib import Path

def create_adapter(entry):
    Path(__file__).with_name("init_count").open("a").write("x")
    class A:
        def predict(self, image):
            return {
                "status": "classified",
                "predicted_class": entry["classes"][0],
                "confidence": 0.9,
                "model_version": entry["version"],
            }
    return A()
"""

client = TestClient(disease_app, raise_server_exceptions=False)
RAW = None  # built lazily


def _raw():
    global RAW
    if RAW is None:
        from tests_disease.parallel_s4.helpers import synthetic_leaf_jpeg

        RAW = synthetic_leaf_jpeg()
    return RAW


def _synth(size=(300, 240)):
    return Image.new("RGB", size, (70, 135, 70))


def _plugin_spec(sandbox, key, version, classes=None):
    model_dir = sandbox / "models" / "tomato" / key
    model_dir.mkdir(parents=True, exist_ok=True)
    (model_dir / "weights.bin").write_bytes(b"plugin-weights-never-loaded")
    (model_dir / "adapter.py").write_text(PLUGIN_ADAPTER_SRC, encoding="utf-8")
    spec = {
        "architecture": "test plugin, no model",
        "version": version,
        "adapter_type": "python_plugin_v1",
        "classes": classes or ["Tomato___Cache_probe"],
        "confidence_unit": "probability",
        "preprocessing": {"classifier_input": [224, 224]},
        "weights": f"models/tomato/{key}/weights.bin",
        "implementation": f"models/tomato/{key}/adapter.py",
    }
    path = sandbox / f"spec_{key}.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    return path


def _sandbox(tmp_path, monkeypatch, extra_files=()):
    from tests_disease.parallel_s4.helpers import sandbox_model_registry

    return sandbox_model_registry(tmp_path, monkeypatch, extra_files=list(extra_files))


# ==========================================================================
# R03 §7.1 — cucumber detector / ancillary identity (real artifacts)
# ==========================================================================

CUC_REAL = [
    "models/cucumber/v1/bestmodel.pt",
    "models/cucumber/v1/lesion_detector_yolo11n.pt",
    "models/cucumber/v1/inference.py",
    "models/cucumber/v1/portable_preprocessing.py",
    "models/cucumber/v1/frozen_policy.json",
]


def test_f04_cucumber_valid_ancillary_identity_reverified(tmp_path, monkeypatch):
    """Valid unchanged ancillary identity: real detector + classifier digests
    re-verify through the actual ensure_artifact path (sandbox copies).
    (cucumber v1 carries pins for weights and detector; implementation is
    verified for existence only — registration self-fills its pin.)"""
    sandbox = _sandbox(tmp_path, monkeypatch, extra_files=CUC_REAL)
    entry = registry.read_registry()["models"]["cucumber"]["v1"]
    for field in ("weights", "detector"):
        resolved = registry.ensure_artifact(entry[field], entry[field + "_sha256"])
        assert resolved.is_file()
    # implementation has no digest pin in v1 (covered by class-order checks);
    # verify the artifact exists and is the registered path.
    assert (registry.ROOT / entry["implementation"]).is_file()
    # On-disk equality with registry pins.
    import hashlib

    def sh(p):
        return hashlib.sha256((sandbox / p).read_bytes()).hexdigest()

    assert sh(entry["weights"]) == entry["weights_sha256"]
    assert sh(entry["detector"]) == entry["detector_sha256"]


def _stage_real_entry(sandbox, crop, key, real):
    """Copy the real version directory's artifacts into the sandbox under the
    NEW key's version directory (registration requires version-owned artifact
    paths; the cucumber adapter also loads sibling portable_preprocessing.py
    at activation). Originals are never modified."""
    src_dir = registry.ROOT / real["weights"].rsplit("/", 1)[0]
    dst_dir = sandbox / f"models/{crop}/{key}"
    dst_dir.mkdir(parents=True, exist_ok=True)
    staged: dict[str, str] = {}
    for src in sorted(src_dir.iterdir()):
        if src.is_file():
            (dst_dir / src.name).write_bytes(src.read_bytes())
    for field in ("weights", "detector", "implementation"):
        if field in real:
            staged[field] = f"models/{crop}/{key}/" + real[field].rsplit("/", 1)[-1]
    return staged


def test_f04_cucumber_wrong_detector_digest_refused_at_registration(tmp_path, monkeypatch):
    """Supported registration refuses a spec whose pinned detector digest does
    not match the artifact bytes (MOD01 sub-obligation: wrong digest reject).
    Files are staged under the candidate version dir (path rule) with a WRONG
    detector pin so the digest check is the failing condition."""
    sandbox = _sandbox(tmp_path, monkeypatch, extra_files=CUC_REAL)
    real = registry.read_registry()["models"]["cucumber"]["v1"]
    staged = _stage_real_entry(sandbox, "cucumber", "v9cand", real)
    spec = {
        "architecture": real["architecture"],
        "version": "cucumber-model-v9-cand",
        "adapter_type": "cucumber_hybrid_v1",
        "classes": real["classes"],
        "confidence_unit": "percent",
        "preprocessing": real["preprocessing"],
        "weights": staged["weights"],
        "detector": staged["detector"],
        "implementation": staged["implementation"],
        "detector_sha256": "1" * 64,   # wrong pinned digest
    }
    spec_path = sandbox / "spec_cuc_bad.json"
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    with pytest.raises(ReleaseError, match="Checksum mismatch for detector"):
        register("cucumber", "v9cand", spec_path)
    # Registration refusal leaves active + registry bytes unchanged.
    assert registry.read_registry()["active"]["cucumber"] == "v1"


def test_f04_cucumber_detector_artifact_mismatch_refused(tmp_path, monkeypatch):
    """Detector artifact swapped (bytes differ from the pinned digest) is
    refused at construction/ensure time — never silently accepted."""
    sandbox = _sandbox(tmp_path, monkeypatch, extra_files=CUC_REAL)
    entry = registry.read_registry()["models"]["cucumber"]["v1"]
    # Isolated-copy mutation probe: overwrite the SANDBOX detector copy only.
    det = sandbox / entry["detector"]
    det.write_bytes(det.read_bytes() + b"tamper")
    with pytest.raises(Exception, match="Artifact SHA-256 mismatch"):
        registry.ensure_artifact(entry["detector"], entry["detector_sha256"])


def test_f04_original_detector_artifact_untouched_by_sandbox_probes():
    """Originals never modified: live detector still matches registry pin."""
    entry = registry.read_registry()["models"]["cucumber"]["v1"]
    import hashlib

    p = registry.ROOT / entry["detector"]
    assert hashlib.sha256(p.read_bytes()).hexdigest() == entry["detector_sha256"]


def test_mod01_cucumber_duplicate_key_and_public_version_refused(tmp_path, monkeypatch):
    """MOD01 registration sub-obligations on the real cucumber entry: duplicate
    key refused; duplicate public version under a new key refused."""
    sandbox = _sandbox(tmp_path, monkeypatch, extra_files=CUC_REAL)
    real = registry.read_registry()["models"]["cucumber"]["v1"]

    def spec_for(key, version):
        staged = _stage_real_entry(sandbox, "cucumber", key, real)
        spec = {
            "architecture": real["architecture"],
            "version": version,
            "adapter_type": "cucumber_hybrid_v1",
            "classes": real["classes"],
            "confidence_unit": "percent",
            "preprocessing": real["preprocessing"],
            **staged,
        }
        p = sandbox / f"spec_{key}.json"
        p.write_text(json.dumps(spec), encoding="utf-8")
        return p

    # Same key as existing v1 -> refused.
    with pytest.raises(ReleaseError, match="already registered"):
        register("cucumber", "v1", spec_for("v1", "cucumber-model-v9-other"))
    # New key, same PUBLIC version -> refused.
    with pytest.raises(ReleaseError, match="unique within each crop"):
        register("cucumber", "v2", spec_for("v2", real["version"]))
    assert registry.read_registry()["active"]["cucumber"] == "v1"


def test_mod01_cucumber_new_version_registers_but_incompatible_smoke_rejected(
    tmp_path, monkeypatch
):
    """Supported new-version registration SUCCEEDS (digests re-verified from
    real bytes), but activation is REJECTED because the frozen pipeline pins
    public model_version == policy version (incompatible candidate smoke) —
    active selection and audit/history stay unchanged (MOD01 outcome)."""
    sandbox = _sandbox(tmp_path, monkeypatch, extra_files=CUC_REAL)
    real = registry.read_registry()["models"]["cucumber"]["v1"]
    staged = _stage_real_entry(sandbox, "cucumber", "v2", real)
    spec = {
        "architecture": real["architecture"],
        "version": "cucumber-model-v1.0.1-candidate",
        "adapter_type": "cucumber_hybrid_v1",
        "classes": real["classes"],
        "confidence_unit": "percent",
        "preprocessing": real["preprocessing"],
        **staged,
    }
    spec_path = sandbox / "spec_cuc_v2.json"
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    registered = register("cucumber", "v2", spec_path)
    assert registered["release_status"] == "development_only_unvalidated"
    # Digests were recomputed from the real bytes at registration.
    assert registered["detector_sha256"] == real["detector_sha256"]
    assert registered["weights_sha256"] == real["weights_sha256"]
    # Register never activates.
    assert registry.read_registry()["active"]["cucumber"] == "v1"

    before = registry.REGISTRY_PATH.read_bytes()
    history = sandbox / "MODEL_RELEASE_HISTORY.jsonl"
    history_before = history.read_bytes() if history.exists() else b""
    # Activation preflight runs a real smoke: the frozen pipeline reports
    # public model_version == policy version, which != candidate public
    # version -> contract error -> refused activation (activate does not
    # wrap preflight exceptions; either raw contract error or ReleaseError
    # proves refusal) -> no activation commit.
    from agrisense.adapters import PredictionContractError

    with pytest.raises((ReleaseError, PredictionContractError)):
        activate("cucumber", "v2")
    assert registry.REGISTRY_PATH.read_bytes() == before
    assert registry.read_registry()["active"]["cucumber"] == "v1"
    if history.exists():
        # No new audit lines from the failed activation.
        assert history.read_bytes() == history_before


# ==========================================================================
# R03 §7.2 — warm-cache semantics
# ==========================================================================

def test_f04_warm_cache_same_identity_hits_distinct_identity_rebuilds(
    tmp_path, monkeypatch
):
    """Cold construction -> repeated identical lookup (hit) -> compatible NEW
    registered version (distinct key, rebuild) -> rejected ancillary mismatch
    (loud failure, no stale reuse)."""
    sandbox = _sandbox(tmp_path, monkeypatch)
    spec = _plugin_spec(sandbox, key="v2warm", version="tomato-v2-warm")
    register("tomato", "v2warm", spec)
    get_adapter.cache_clear()

    a1 = get_adapter("tomato", "v2warm",
                     registry.read_registry()["models"]["tomato"]["v2warm"]["weights_sha256"])
    info_after_cold = get_adapter.cache_info()
    assert info_after_cold.misses == 1 and info_after_cold.hits == 0

    a2 = get_adapter("tomato", "v2warm",
                     registry.read_registry()["models"]["tomato"]["v2warm"]["weights_sha256"])
    assert a1 is a2
    info_after_warm = get_adapter.cache_info()
    assert info_after_warm.hits == 1  # repeated same-identity lookup

    # Changed supported identity (different digest) -> distinct routing key:
    # cache MISS + construction-time verification failure (no stale reuse).
    with pytest.raises(Exception, match="Registry changed during adapter load"):
        get_adapter("tomato", "v2warm", "0" * 64)
    assert get_adapter.cache_info().misses == 2
    get_adapter.cache_clear()


def test_f04_rejected_ancillary_mismatch_never_serves_stale_adapter(
    tmp_path, monkeypatch
):
    """Rejected ancillary mismatch fails loudly at construction; the previously
    cached good adapter remains keyed to its own digest and is only reachable
    under that exact key (no aliasing)."""
    sandbox = _sandbox(tmp_path, monkeypatch)
    spec = _plugin_spec(sandbox, key="v2anc", version="tomato-v2-anc")
    register("tomato", "v2anc", spec)
    get_adapter.cache_clear()
    entry = registry.read_registry()["models"]["tomato"]["v2anc"]
    good = get_adapter("tomato", "v2anc", entry["weights_sha256"])
    # Tamper the SANDBOX weights copy (isolated external-mutation probe,
    # labeled: out-of-contract mutation against an isolated copy).
    (sandbox / entry["weights"]).write_bytes(b"different-bytes")
    # Same digest key still serves the warm adapter (construction-time check
    # only — continuous warm-cache rehashing is NOT part of the contract).
    again = get_adapter("tomato", "v2anc", entry["weights_sha256"])
    assert again is good
    # A fresh identity (new digest) constructs anew and fails verification.
    with pytest.raises(Exception, match="Registry changed during adapter load"):
        get_adapter("tomato", "v2anc", "f" * 64)
    get_adapter.cache_clear()


# ==========================================================================
# R03 §7.3 — activation, actual routing, rollback (PLUGIN candidate labeled,
# REAL frozen inference around the cycle)
# ==========================================================================

def test_mod02_plugin_activation_routing_rollback_with_real_frozen_inference(
    tmp_path, monkeypatch
):
    """PLUGIN_* activation mechanics + REAL_* frozen tomato inference on both
    sides of the cycle and after rollback, at the actual HTTP boundary."""
    real_entry = registry.read_registry()["models"]["tomato"]["v1"]
    sandbox = _sandbox(
        tmp_path, monkeypatch,
        extra_files=[real_entry["weights"], real_entry["class_names"],
                     "agrisense/adapters.py"],
    )
    # Baseline REAL frozen route + client envelope (active v1).
    r0 = client.post(
        "/api/v1/disease/predict",
        data={"crop_type": "tomato", "setting": "greenhouse", "stage": "vegetative"},
        files={"file": ("leaf.jpg", _raw(), "image/jpeg")},
    )
    assert r0.status_code == 200, r0.text[:300]
    b0 = r0.json()
    assert b0["prediction"]["model_registry_key"] == "v1"
    assert b0["prediction"]["model_version"] == real_entry["version"]
    assert set(b0) == {"prediction", "image_validation", "rule_5", "limitations"}

    # PLUGIN candidate registration + activation (controlled mechanics).
    spec = _plugin_spec(sandbox, key="v2roll", version="tomato-v2-rolltest")
    register("tomato", "v2roll", spec)
    outcome = activate("tomato", "v2roll")
    assert outcome["active_after"] == "v2roll"
    assert outcome["scientific_accuracy_checked"] is False
    assert registry.read_registry()["active"]["tomato"] == "v2roll"

    # Actual candidate routing through the real HTTP route.
    get_adapter.cache_clear()
    r1 = client.post(
        "/api/v1/disease/predict",
        data={"crop_type": "tomato", "setting": "greenhouse", "stage": "vegetative"},
        files={"file": ("leaf.jpg", _raw(), "image/jpeg")},
    )
    assert r1.status_code == 200, r1.text[:300]
    b1 = r1.json()
    assert b1["prediction"]["model_registry_key"] == "v2roll"
    assert b1["prediction"]["model_version"] == "tomato-v2-rolltest"
    # Stable client envelope across the replacement (MOD12 sub-obligation).
    assert set(b1) == set(b0)
    assert sorted(b1["rule_5"]["details"])  # same details container present
    assert b1["rule_5"]["details"]["automatic_treatment"] is False
    # No unrelated crop/version fallback: requested tomato -> tomato keys only.
    assert b1["prediction"]["crop_type"] == "tomato"

    # Rejected activation preserving current selection: bad-digest candidate.
    cand = copy.deepcopy(registry.read_registry()["models"]["tomato"]["v1"])
    cand["version"] = "tomato-v2-bad"
    cand["weights_sha256"] = "0" * 64
    data = registry.read_registry()
    data["models"]["tomato"]["v2bad"] = cand
    registry.REGISTRY_PATH.write_text(json.dumps(data), encoding="utf-8")
    active_before = registry.read_registry()["active"]["tomato"]
    with pytest.raises(ReleaseError, match="Checksum mismatch"):
        activate("tomato", "v2bad")
    assert registry.read_registry()["active"]["tomato"] == active_before

    # Rollback through the actual supported lifecycle.
    outcome = activate("tomato", "v1")
    assert outcome["active_after"] == "v1"
    assert registry.read_registry()["active"]["tomato"] == "v1"
    get_adapter.cache_clear()

    # ACTUAL frozen model inference after rollback + post-rollback response.
    r2 = client.post(
        "/api/v1/disease/predict",
        data={"crop_type": "tomato", "setting": "greenhouse", "stage": "vegetative"},
        files={"file": ("leaf.jpg", _raw(), "image/jpeg")},
    )
    assert r2.status_code == 200, r2.text[:300]
    b2 = r2.json()
    assert b2["prediction"]["model_registry_key"] == "v1"
    assert b2["prediction"]["model_version"] == real_entry["version"]
    assert b2["prediction"]["status"] == "classified"
    assert 0.0 <= b2["prediction"]["confidence"] <= 1.0
    assert set(b2) == set(b0)  # envelope stable after rollback
    details = b2["rule_5"]["details"]
    assert details["automatic_treatment"] is False
    assert details["guidance_only_no_actuation"] is True
    assert details["diagnosis_confirmed"] is False

    # Audit trail exists in the sandbox and records the cycle.
    history = sandbox / "MODEL_RELEASE_HISTORY.jsonl"
    assert history.is_file()
    ops = [json.loads(x)["operation"] for x in
           history.read_text().splitlines() if x.strip()]
    assert ops.count("activate") >= 2
    get_adapter.cache_clear()


def test_f04_rollback_rereads_real_frozen_direct_inference():
    """REAL frozen tomato inference at the adapter layer (post-cycle sanity,
    independent of any sandbox): unmocked direct predict."""
    from agrisense.images import read_upload

    image, info = read_upload(_raw())
    assert info["format"] == "JPEG"
    out = predict("tomato", image)
    assert out["model_registry_key"] == "v1"
    assert out["status"] == "classified"
    assert out["model_release_status"] == "validation_blocked_development_only"
    assert 0.0 <= out["confidence"] <= 1.0


# ==========================================================================
# R03 §7.4 — bounded concurrency / in-flight version consistency
# ==========================================================================

def test_mod09_bounded_concurrent_selection_version_consistency(
    tmp_path, monkeypatch
):
    """Bounded threads observe select_model while activation flips active
    between v1 (real frozen entry) and a plugin candidate. Every observation
    must be an internally consistent (key -> public version) pair — never a
    crossed key/version. This establishes version consistency for the
    operation at the routing boundary; deterministic SHA pre-write rejection
    is covered separately; shared locking/restart atomicity is NOT claimed
    (CENTRALLY_OWNED_INTEGRATION_DEPENDENCY)."""
    real_entry = registry.read_registry()["models"]["tomato"]["v1"]
    sandbox = _sandbox(
        tmp_path, monkeypatch,
        extra_files=[real_entry["weights"], real_entry["class_names"],
                     "agrisense/adapters.py"],
    )
    spec = _plugin_spec(sandbox, key="v2conc", version="tomato-v2-conc")
    register("tomato", "v2conc", spec)

    expected_versions = {
        "v1": real_entry["version"],
        "v2conc": "tomato-v2-conc",
    }
    stop = threading.Event()
    violations: list[str] = []
    observations = {"n": 0}
    lock = threading.Lock()

    def reader():
        while not stop.is_set():
            key, entry = registry.select_model("tomato", None)
            got = entry["version"]
            want = expected_versions.get(key)
            with lock:
                observations["n"] += 1
            if want is None or got != want:
                violations.append(f"key={key} version={got!r} expected={want!r}")
                return

    threads = [threading.Thread(target=reader) for _ in range(4)]
    for t in threads:
        t.start()
    try:
        for _ in range(12):
            activate("tomato", "v2conc")
            activate("tomato", "v1")
    finally:
        stop.set()
        for t in threads:
            t.join(timeout=30)

    assert not violations, violations[:5]
    assert observations["n"] > 0
    # Final state is the rolled-back frozen selection.
    assert registry.read_registry()["active"]["tomato"] == "v1"
    get_adapter.cache_clear()


def test_mod07_active_entry_removal_attempt_fails_closed(tmp_path, monkeypatch):
    """Attempt to remove the ACTIVE model entry from an isolated registry
    copy: routing fails closed (no fallback to any other crop/version) and
    the frozen original registry remains untouched. There is no removal API;
    out-of-contract entry deletion cannot produce silent substitution."""
    sandbox = _sandbox(tmp_path, monkeypatch)
    data = registry.read_registry()
    removed_version = data["active"]["tomato"]
    del data["models"]["tomato"][removed_version]
    registry.REGISTRY_PATH.write_text(json.dumps(data), encoding="utf-8")
    from agrisense.registry import RegistryError

    with pytest.raises(RegistryError):
        registry.select_model("tomato", None)
    # Original production registry (outside sandbox) still intact — asserted
    # by the un-sandboxed test below.


def test_mod07_original_registry_intact_after_removal_probe():
    """Originals: production model registry still contains both active keys."""
    data = registry.read_registry()
    assert "v1" in data["models"]["tomato"]
    assert "v1" in data["models"]["cucumber"]
    assert data["active"]["tomato"] == "v1"
    assert data["active"]["cucumber"] == "v1"
