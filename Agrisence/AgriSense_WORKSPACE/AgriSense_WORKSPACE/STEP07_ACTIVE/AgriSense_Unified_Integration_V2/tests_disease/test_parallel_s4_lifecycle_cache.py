"""A2 CP02 — S4-F04 reproduction: adapter cache identity vs lifecycle rules.

Hypothesis under test: stale or incompatible artifact reuse is prevented by
existing lifecycle guarantees (version-keyed immutable registration, unique
public version names, digest-verified preflight/activation, digest-bound
adapter cache keys, per-call registry read) — NOT merely by one digest being
absent/present in a cache key.

Obligation mapping (corrected per canonical V4 MOD-01..12 table):
- MOD01_*: registration digest rejection preserving active (MOD-01
  sub-obligation).
- MOD02_*: activation -> routing -> rollback inside the sandbox (MOD-02
  sub-obligation).
- F04_*: adapter-cache identity semantics (review-hypothesis evidence).
- OBL_*: descriptive sub-obligations that do NOT establish a complete
  canonical MOD by themselves — manifest snapshot stability is a MOD-12
  sub-property; select_model fail-closed is a MOD-07 fail-closed sub-property;
  the deterministic concurrent-write precheck is MOD09-adjacent but is NOT
  genuine in-flight concurrency evidence (see
  test_parallel_s4_f04_ancillary_lifecycle.py::test_mod09_* for the threaded
  version-consistency sub-obligation); absence of a removal API is a MOD-07
  surface sub-property, not the full canonical MOD-07 requirement.
  MOD-06 (sensor suspension), MOD-08 (transport adapter) and the full
  MOD-09/MOD-12 system requirements are NOT established by this file.

All lifecycle activity runs in a tmp sandbox; production registry and
artifacts are never written.
"""
from __future__ import annotations

import torch  # noqa: F401  (must precede any tensorflow import)

import copy
import json

import pytest
from PIL import Image

import agrisense.adapters as adapters
import agrisense.model_lifecycle as life
import agrisense.registry as registry
from agrisense.adapters import get_adapter, predict
from agrisense.model_lifecycle import ReleaseError, activate, register

from tests_disease.parallel_s4.helpers import sandbox_model_registry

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


def _plugin_spec(sandbox, key, version):
    """Build a sandbox python_plugin_v1 model under the sandbox ROOT."""
    model_dir = sandbox / "models" / "tomato" / key
    model_dir.mkdir(parents=True, exist_ok=True)
    (model_dir / "weights.bin").write_bytes(b"plugin-weights-never-loaded")
    (model_dir / "adapter.py").write_text(PLUGIN_ADAPTER_SRC, encoding="utf-8")
    spec = {
        "architecture": "test plugin, no model",
        "version": version,
        "adapter_type": "python_plugin_v1",
        "classes": ["Tomato___Cache_probe"],
        "confidence_unit": "probability",
        "preprocessing": {"classifier_input": [224, 224]},
        "weights": f"models/tomato/{key}/weights.bin",
        "implementation": f"models/tomato/{key}/adapter.py",
    }
    spec_path = sandbox / f"spec_{key}.json"
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    return spec_path


def _init_count(sandbox, key):
    path = sandbox / "models" / "tomato" / key / "init_count"
    return len(path.read_text()) if path.is_file() else 0


# --------------------------------------------------------------------------
# F04: cache identity — version + digest bound, registry re-read per call
# --------------------------------------------------------------------------

def test_f04_adapter_cache_keyed_by_crop_version_digest(tmp_path, monkeypatch):
    """Cache hits require identical (crop, version, weights digest); a
    different digest is a different cache key (no reuse across digests)."""
    sandbox = sandbox_model_registry(tmp_path, monkeypatch)
    spec = _plugin_spec(sandbox, key="vkey", version="tomato-vkey-cache-test")
    register("tomato", "vkey", spec)
    get_adapter.cache_clear()
    entry = registry.read_registry()["models"]["tomato"]["vkey"]
    sha = entry["weights_sha256"]

    a1 = get_adapter("tomato", "vkey", sha)
    a2 = get_adapter("tomato", "vkey", sha)
    assert a1 is a2
    assert _init_count(sandbox, "vkey") == 1  # single construction (hit on 2nd)
    # Same version, different digest -> different key -> cache miss -> the
    # digest gate inside get_adapter fails loudly before construction.
    with pytest.raises(Exception, match="Registry changed during adapter load"):
        get_adapter("tomato", "vkey", "0" * 64)
    assert _init_count(sandbox, "vkey") == 1  # adapter construction never reached
    info = get_adapter.cache_info()
    assert info.hits >= 1 and info.misses >= 2
    get_adapter.cache_clear()


def test_f04_predict_rereads_registry_and_binds_digest_each_call(tmp_path, monkeypatch):
    """adapters.predict re-reads the registry on every call and passes the
    CURRENT weights digest into get_adapter — a changed digest is a cache
    miss (fresh construction), never a stale hit under the old entry."""
    sandbox = sandbox_model_registry(tmp_path, monkeypatch)
    spec = _plugin_spec(sandbox, key="v2cache", version="tomato-v2-cache-test")
    register("tomato", "v2cache", spec)
    get_adapter.cache_clear()

    entry_v2 = registry.read_registry()["models"]["tomato"]["v2cache"]
    sha_v2 = entry_v2["weights_sha256"]
    img = Image.new("RGB", (120, 100), (70, 135, 70))

    out1 = predict("tomato", img, version="v2cache")
    assert out1["model_registry_key"] == "v2cache"
    assert out1["confidence"] == 0.9
    assert _init_count(sandbox, "v2cache") == 1

    # Simulate a registry that now pins a DIFFERENT digest for the same key:
    # next predict must MISS the old cache entry, construct afresh, and the
    # fresh construction must FAIL the digest re-verification (loud, no stale
    # silent reuse).
    data = registry.read_registry()
    data["models"]["tomato"]["v2cache"]["weights_sha256"] = "0" * 64
    registry.REGISTRY_PATH.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(Exception, match="Artifact SHA-256 mismatch"):
        predict("tomato", img, version="v2cache")
    assert _init_count(sandbox, "v2cache") == 1  # construction attempted, failed

    # The ORIGINAL digest key still maps to its original cache entry (hit).
    again = get_adapter("tomato", "v2cache", sha_v2)
    assert again is not None
    assert _init_count(sandbox, "v2cache") == 1  # hit, no new construction
    get_adapter.cache_clear()


def test_f04_duplicate_registration_and_public_version_refused(tmp_path, monkeypatch):
    """F04 identity: lifecycle registration refuses in-place overwrite of an
    existing key and refuses a duplicate public version under a new key, so
    any artifact change must mint a new key/version — which is a new cache
    key (supported registration surface; not a full canonical MOD claim)."""
    sandbox = sandbox_model_registry(tmp_path, monkeypatch)
    p3 = _plugin_spec(sandbox, key="v3", version="tomato-v3-lifecycle")
    register("tomato", "v3", p3)
    # Same key refused (never overwrite versions in place).
    with pytest.raises(ReleaseError, match="already registered"):
        register("tomato", "v3", p3)
    # Same PUBLIC version under a new key refused (forces a version bump).
    p4 = _plugin_spec(sandbox, key="v4", version="tomato-v3-lifecycle")
    with pytest.raises(ReleaseError, match="unique within each crop"):
        register("tomato", "v4", p4)
    # Active selection untouched by either rejected registration.
    assert registry.read_registry()["active"]["tomato"] == "v1"


# --------------------------------------------------------------------------
# MOD-01 sub-obligation: rejected candidate preserves active selection
# --------------------------------------------------------------------------

def test_mod01_wrong_digest_candidate_preserves_active(tmp_path, monkeypatch):
    real_entry = registry.read_registry()["models"]["tomato"]["v1"]
    sandbox_model_registry(tmp_path, monkeypatch, extra_files=[real_entry["weights"]])
    data = registry.read_registry()
    cand = copy.deepcopy(data["models"]["tomato"]["v1"])
    cand["version"] = "tomato-v2-bad-digest"
    cand["weights_sha256"] = "0" * 64
    data["models"]["tomato"]["v2"] = cand
    registry.REGISTRY_PATH.write_text(json.dumps(data), encoding="utf-8")
    before = registry.REGISTRY_PATH.read_bytes()

    with pytest.raises(ReleaseError, match="Checksum mismatch"):
        activate("tomato", "v2")

    assert registry.read_registry()["active"]["tomato"] == "v1"
    assert registry.REGISTRY_PATH.read_bytes() == before


# --------------------------------------------------------------------------
# MOD-02 sub-obligation: activation -> routing -> rollback inside the sandbox
# --------------------------------------------------------------------------

def test_mod02_activate_route_rollback_sandbox(tmp_path, monkeypatch):
    real_entry = registry.read_registry()["models"]["tomato"]["v1"]
    sandbox = sandbox_model_registry(
        tmp_path,
        monkeypatch,
        extra_files=[
            real_entry["weights"],
            real_entry["class_names"],
            "agrisense/adapters.py",
        ],
    )
    spec_path = _plugin_spec(sandbox, key="v2", version="tomato-v2-activation-test")
    register("tomato", "v2", spec_path)
    assert registry.read_registry()["active"]["tomato"] == "v1"  # register never activates

    # Preflight/activate v2: technical smoke via the plugin (no real science).
    outcome = activate("tomato", "v2")
    assert outcome["active_after"] == "v2"
    assert outcome["scientific_accuracy_checked"] is False
    assert registry.read_registry()["active"]["tomato"] == "v2"

    # Routing reflects activation.
    ver, entry = registry.select_model("tomato", None)
    assert ver == "v2" and entry["version"] == "tomato-v2-activation-test"
    # predict() follows the active key.
    get_adapter.cache_clear()
    out = predict("tomato", Image.new("RGB", (120, 100), (70, 135, 70)))
    assert out["model_registry_key"] == "v2"

    # Rollback to v1 (real checkpoint smoke — technical only, not accuracy).
    outcome = activate("tomato", "v1")
    assert outcome["active_after"] == "v1"
    assert registry.read_registry()["active"]["tomato"] == "v1"
    ver, entry = registry.select_model("tomato", None)
    assert ver == "v1"
    # Audit trail exists in the sandbox (no production history file touched).
    history = sandbox / "MODEL_RELEASE_HISTORY.jsonl"
    assert history.is_file()
    lines = [json.loads(x) for x in history.read_text().splitlines() if x.strip()]
    assert [x["operation"] for x in lines].count("activate") >= 2
    assert all(x["new_active"] in ("v1", "v2") for x in lines)
    get_adapter.cache_clear()


# --------------------------------------------------------------------------
# Deterministic concurrent-write precheck (MOD09-adjacent; NOT MOD-02 and
# NOT genuine in-flight concurrency — the threaded MOD-09 sub-obligation
# lives in test_parallel_s4_f04_ancillary_lifecycle.py)
# --------------------------------------------------------------------------

def test_obligation_concurrent_registry_write_precheck_deterministic(tmp_path, monkeypatch):
    sandbox_model_registry(tmp_path, monkeypatch)
    before = registry.REGISTRY_PATH.read_bytes()
    calls = {"n": 0}
    real_sha = life._sha

    def _racing_sha(path):
        calls["n"] += 1
        if calls["n"] == 1:
            return real_sha(path)
        return "f" * 64  # concurrent writer between check and commit

    monkeypatch.setattr(life, "_sha", _racing_sha)
    with pytest.raises(ReleaseError, match="Concurrent registry modification"):
        life._atomic_registry_write(
            registry.read_registry(), operation="activate", crop="tomato", key="v1"
        )
    assert registry.REGISTRY_PATH.read_bytes() == before
    assert calls["n"] == 2


# --------------------------------------------------------------------------
# Select-model fail-closed (MOD-07 sub) + manifest snapshot stability
# (MOD-12 sub) — neither is a full canonical MOD acceptance
# --------------------------------------------------------------------------

def test_obligation_select_model_fails_closed_manifest_snapshot():
    ver, entry = registry.select_model("tomato", None)
    assert ver == registry.read_registry()["active"]["tomato"]
    with pytest.raises(ValueError, match="Unknown model version"):
        registry.select_model("tomato", "no-such-version")
    with pytest.raises(ValueError, match="crop_type must be cucumber or tomato"):
        registry.select_model("potato", None)
    m1, m2 = registry.manifest(), registry.manifest()
    assert m1 == m2
    assert set(m1["models"]) == {"tomato", "cucumber"}
    assert m1["active"] == registry.read_registry()["active"]


def test_obligation_no_removal_api_exists():
    """MOD-07 surface sub-property: the supported lifecycle module exposes
    no remove/retire/delete/unregister operation, so the supported surface
    cannot delete active/rollback/referenced artifacts. Full canonical MOD-07
    (refused removal + safe retirement at system level) is a centrally owned
    integration dependency and is NOT established by this test alone."""
    for name in ("remove", "retire", "delete", "unregister"):
        assert not hasattr(life, name), name
