"""G04's adoption of the pinned P7 components -- reuse by identity, not by copy.

The directive says *reuse compatible P7 components rather than implementing a duplicate alerts
platform*, and P7's own adoption record says the compatible parts are the **pure** ones. So this
module loads P7's pure evidence adapter (`adapter.py`) from the pinned reference
`parallel/p7-g04-alerts-notifications @ dbad70eb…` by reading the blob out of Git, verifying its
SHA-256 against the digest recorded here, and executing it as a module **in memory**. Nothing is
copied into this lane, nothing is written from P7, and the pinned ref is only ever read.

Why the adapter and not P7's lifecycle/outbox/indicator modules: those three are explicitly
*fixture-classed* (`principal-fixture-`, `recipient-fixture-`, `synthetic-destination:` identifier
grammars, disposable SQLite schema v1, `SYNTHETIC_CLOCK_SEMANTICS`). P7's adoption gate 4 states
plainly that a fixture receipt "cannot substitute" for an accepted contract, so importing that
machinery into a product path would launder fixtures into production. Their **policy values** are
adopted instead -- recorded here with the digest of the file they came from -- and their
fail-closed seams (`request_resolution`, `request_indicator_intent`) are left alone: G04 has its
own evidence-gated resolution and indicator policy, which is the thing those seams refuse to
invent.

If the pinned blob cannot be read or does not match its digest, G04 refuses (`P7_REUSE_UNAVAILABLE`)
rather than silently substituting its own implementation.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import types

from services.g04.constants import MAX_ATTEMPTS, RETRY_BACKOFF_SECONDS, YELLOW_DURATION_SECONDS
from services.g04.errors import G04Refused

P7_REF = "dbad70eb21ea8e12644b78b600b69e34ee35cf97"
P7_LANE_ROOT = "scripts/parallel/p7_alerts_notifications"

#: SHA-256 of each pinned P7 blob this candidate depends on. The adapter is executed; the policy
#: files are recorded for provenance only.
PINNED = {
    "adapter.py": "3eb90d1ff577ab876171b43838984d0b505b07a2078b93c8b22220aa3ce561bc",
    "cp02_lifecycle.py": "8a215cdbb954a890e4dbd20a5866260157ec7bd37c6cca9f79b727d87c36e589",
    "cp03_outbox.py": "c808190891ce564f3e73e3275e1daa19d1cf1e05422cfe1fdf41742de32118a1",
    "cp04_indicators.py": "010316de81d16bd92c9afef32751fc88508bdcfdd96f0b2bf0b24ab299a36c38",
}

ADOPTED_POLICY = {
    "MAX_ATTEMPTS": {"value": MAX_ATTEMPTS, "source": "cp03_outbox.py:MAX_ATTEMPTS"},
    "RETRY_BACKOFF_SECONDS": {"value": list(RETRY_BACKOFF_SECONDS),
                              "source": "cp03_outbox.py:RETRY_BACKOFF_SECONDS"},
    "YELLOW_DURATION_SECONDS": {"value": YELLOW_DURATION_SECONDS,
                                "source": "cp04_indicators.py:YELLOW_DURATION_SECONDS"},
    "delivery_vocabulary": {
        "value": ["not_attempted", "queued", "provider_accepted", "delivered",
                  "provider_error", "unknown"],
        "source": "adapter.py:DeliveryState"},
    "candidate_identity": {
        "value": "p7-evidence-candidate/1 (scope + producer-owned source identity; state excluded)",
        "source": "adapter.py:build_notification_candidate"},
}

_ADAPTER_CACHE: dict = {}


def _lane_root() -> str:
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _repo_root() -> str:
    """The work tree root: ref paths are repository-relative, not lane-relative."""
    completed = subprocess.run(["git", "-C", _lane_root(), "rev-parse", "--show-toplevel"],
                              capture_output=True)
    if completed.returncode != 0:
        raise G04Refused("P7_REUSE_UNAVAILABLE", "the pinned P7 reference is not in a work tree")
    return completed.stdout.decode().strip()


def _git(*args: str) -> bytes:
    completed = subprocess.run(["git", "-C", _repo_root(), *args], capture_output=True)
    if completed.returncode != 0:
        raise G04Refused(
            "P7_REUSE_UNAVAILABLE",
            f"could not read the pinned P7 reference: {completed.stderr.decode().strip()[:200]}")
    return completed.stdout


def _resolve(name: str) -> str:
    """The blob path of one P7 file at the pinned ref, whatever layout that ref used."""
    listing = _git("ls-tree", "-r", "--name-only", P7_REF).decode("utf-8", "replace")
    matches = [line for line in listing.splitlines()
               if line.endswith(f"{P7_LANE_ROOT}/{name}")]
    if not matches:
        raise G04Refused("P7_REUSE_UNAVAILABLE", f"{name} is absent from {P7_REF}")
    return sorted(matches, key=len)[0]


def blob_facts(name: str) -> dict:
    """Fetch one pinned P7 file and verify it against its recorded digest."""
    path = _resolve(name)
    payload = _git("show", f"{P7_REF}:{path}")
    digest = hashlib.sha256(payload).hexdigest()
    expected = PINNED.get(name)
    if expected is not None and digest != expected:
        raise G04Refused(
            "P7_REUSE_UNAVAILABLE",
            f"{name} at {P7_REF} hashes {digest}, expected {expected}; refusing to adopt an "
            f"unverified P7 component")
    return {"name": name, "path": path, "sha256": digest, "bytes": len(payload),
            "matches_pin": expected is None or digest == expected}


def load_adapter() -> types.ModuleType:
    """Execute the pinned P7 adapter in memory, after digest verification. Cached."""
    if "adapter" in _ADAPTER_CACHE:
        return _ADAPTER_CACHE["adapter"]
    facts = blob_facts("adapter.py")
    source = _git("show", f"{P7_REF}:{facts['path']}")
    module = types.ModuleType("g04_pinned_p7_adapter")
    module.__dict__["__file__"] = f"<pinned:{P7_REF}:{facts['path']}>"
    sys.modules.setdefault(module.__name__, module)
    exec(compile(source, module.__file__, "exec"), module.__dict__)  # noqa: S102 - pinned bytes
    module.PINNED_SHA256 = facts["sha256"]
    module.PINNED_REF = P7_REF
    _ADAPTER_CACHE["adapter"] = module
    return module


def build_candidate(scope: dict, *, source_family: str, record_id: str, event_id: str,
                    state: str):
    """P7's deterministic candidate identity, applied to a G04 fact.

    Reusing P7's function (rather than re-deriving it) is what keeps G04's dedup identity
    compatible with the candidate's: the key excludes source *state*, so a conflicting replay
    cannot masquerade as a new event, and the separate fingerprint exposes the conflict.
    """
    adapter = load_adapter()
    evidence = adapter.SourceEvidence(
        scope=adapter.EvidenceScope(
            tenant_id=scope["tenant_id"], farm_id=scope["farm_id"], plot_id=scope["plot_id"],
            crop_id=scope["crop_id"], device_id=scope["device_id"]),
        source_family=source_family, source_record_id=record_id, source_event_id=event_id,
        source_state=state)
    return adapter.build_notification_candidate(evidence)


def classify_delivery_state(value) -> str:
    """P7's delivery vocabulary: unknown values never imply delivery."""
    return load_adapter().classify_delivery_state(value).value


def adoption_facts() -> dict:
    """What G04 actually adopted, with the digests that make it checkable."""
    loaded = {}
    for name in PINNED:
        try:
            loaded[name] = blob_facts(name)
        except G04Refused as exc:
            loaded[name] = {"name": name, "error": exc.as_json()}
    return {
        "p7_ref": P7_REF,
        "executed": ["adapter.py"],
        "policy_only": ["cp03_outbox.py", "cp04_indicators.py", "cp02_lifecycle.py"],
        "files": loaded,
        "adopted_policy": ADOPTED_POLICY,
        "not_adopted": [
            "cp02_lifecycle.py durable lifecycle (fixture-classed, disposable schema v1)",
            "cp03_outbox.py outbox engine (fixture identifier grammar, synthetic destinations)",
            "cp04_indicators.py store and DTOs (fixture principals, synthetic receipts)",
        ],
        "reason_not_adopted": (
            "P7 adoption gate 4 and CP04's own record state that fixture receipts and synthetic "
            "principals cannot substitute for accepted contracts; importing that machinery into "
            "a product path would launder fixtures into production"),
    }


__all__ = ["P7_REF", "PINNED", "ADOPTED_POLICY", "adoption_facts", "blob_facts",
           "build_candidate", "classify_delivery_state", "load_adapter"]
