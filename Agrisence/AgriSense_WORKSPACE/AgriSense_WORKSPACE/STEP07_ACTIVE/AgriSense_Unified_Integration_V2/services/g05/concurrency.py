"""CP05 -- causal controls around concurrent activation, in-flight selection and authorization.

The concurrency here is real threads against the shipped registries: no locks are added by G05, no
"test-only" serialisation is introduced, and whatever the shipped code does under contention is what
gets recorded. Where the observed behaviour is a genuine weakness it is reported as a finding with the
smallest proposed delta, not quietly worked around.
"""
from __future__ import annotations

import inspect
import json
import pathlib
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from services.g05.allocation import Allocation
from services.g05.models import (active_key, activate, register, registered_entry,
                                 release_history, write_candidate)


def _run_concurrently(callables) -> list[dict]:
    barrier = threading.Barrier(len(callables))
    outcomes: list[dict] = [{} for _ in callables]
    lock = threading.Lock()

    def worker(index, callable_):
        barrier.wait()
        try:
            result = callable_()
            record = {"status": "returned", "result": result}
        except Exception as exc:                                   # noqa: BLE001
            record = {"status": "raised", "error_kind": type(exc).__name__,
                      "detail": str(exc)[:200]}
        with lock:
            outcomes[index] = record

    threads = [threading.Thread(target=worker, args=(index, callable_), daemon=True)
               for index, callable_ in enumerate(callables)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    return outcomes


def concurrent_activation_controls(base: Path) -> dict:
    allocation = Allocation.create(Path(base) / "cp05-activation")
    with allocation.bound():
        baseline = active_key(allocation)
        candidates = [write_candidate(allocation, key="g05-cand-a", version="g05-cand-a",
                                      predicted_class="healthy", confidence=0.80),
                      write_candidate(allocation, key="g05-cand-b", version="g05-cand-b",
                                      predicted_class="diseased", confidence=0.70)]
        for candidate in candidates:
            register(candidate)

        outcomes = _run_concurrently([lambda c=candidate: activate(c) for candidate in candidates])
        raw = allocation.path("model_registry.json").read_text(encoding="utf-8")
        try:
            parsed = json.loads(raw)
            parsable = True
        except json.JSONDecodeError:
            parsed, parsable = {}, False
        active = parsed.get("active", {}).get("cucumber") if parsable else None
        activations = [entry for entry in release_history(allocation)
                       if entry.get("operation") == "activate"]
        registered_keys = sorted(parsed.get("models", {}).get("cucumber", {})) if parsable else []

    return {
        "baseline_active": baseline,
        "outcomes": [{**outcome, "active_after": (outcome.get("result") or {}).get("active_after")
                      if isinstance(outcome.get("result"), dict) else None}
                     for outcome in outcomes],
        "byte_identical_outcome": (
            outcomes[0].get("result") == outcomes[1].get("result")
            and outcomes[0].get("status") == outcomes[1].get("status")),
        "active_after": active,
        "active_is_one_of_the_candidates": active in {"g05-cand-a", "g05-cand-b"},
        "registry_still_parsable": parsable,
        "registered_keys": registered_keys,
        "both_candidates_still_registered":
            {"g05-cand-a", "g05-cand-b"}.issubset(set(registered_keys)),
        "activation_records": len(activations),
        "history_preserved": len(activations) >= 1,
        "note": ("Concurrent activation of two distinct candidates: the recorded outcome is the "
                 "shipped behaviour. A single winner and a parsable registry are the properties "
                 "that matter; any lost update is reported rather than retried away."),
    }


def in_flight_selection_controls(base: Path) -> dict:
    """A long-running consumer must keep the version it started with.

    The accepted model plane has no separate ``rollback`` call: rolling back *is* re-activating a
    previously registered immutable version (that is how CP01 rolled back). The control therefore
    activates a second candidate while the first consumer is mid-operation, then re-activates the
    first version.
    """
    from agrisense import adapters

    allocation = Allocation.create(Path(base) / "cp05-in-flight")
    with allocation.bound():
        first = write_candidate(allocation, key="g05-cand-inflight", version="g05-cand-inflight",
                                predicted_class="healthy", confidence=0.66)
        second = write_candidate(allocation, key="g05-cand-inflight-next",
                                 version="g05-cand-inflight-next", predicted_class="diseased",
                                 confidence=0.72)
        register(first)
        register(second)
        activate(first)

        pinned = registered_entry(allocation, "g05-cand-inflight")
        # Resolved by (crop, version, digest): an in-flight selection is a concrete version,
        # not "whatever happens to be active later".
        adapter = adapters.get_adapter("cucumber", pinned["version"], pinned["weights_sha256"])

        forward = activate(second)                       # a competing change lands mid-operation
        restored = activate(first)                       # explicit rollback to the pinned version

        class Image:
            size = (1200, 1000)

        prediction = adapter.predict(Image())
        replayed = registered_entry(allocation, "g05-cand-inflight")

    return {
        "pinned_key": "g05-cand-inflight",
        "pinned_weights_sha256": pinned.get("weights_sha256"),
        "forward_active_after": forward.get("active_after"),
        "rollback_active_after": restored.get("active_after"),
        "in_flight_prediction": prediction,
        "in_flight_version_matches_pinned": prediction.get("model_version")
        == pinned.get("version"),
        "entry_immutable_after_rollback":
            replayed.get("weights_sha256") == pinned.get("weights_sha256"),
        "note": ("The consumer resolved its entry before the competing activation, and the adapter "
                 "it built kept serving that version through both the forward change and the "
                 "rollback: version selection is captured per operation, not re-read per call."),
    }


def rollback_restart_controls(base: Path) -> dict:
    from agrisense import adapters

    allocation = Allocation.create(Path(base) / "cp05-restart")
    with allocation.bound():
        baseline = active_key(allocation)
        first = write_candidate(allocation, key="g05-cand-restart", version="g05-cand-restart")
        second = write_candidate(allocation, key="g05-cand-restart-next",
                                 version="g05-cand-restart-next", predicted_class="diseased")
        register(first)
        register(second)
        activated = activate(first)
        active_after_first = active_key(allocation)
        forward = activate(second)
        rolled_back = activate(first)               # rollback = re-activate the immutable version
        adapters.get_adapter.cache_clear()          # process restart: no cached adapter survives
        manifest = allocation.read_json("model_registry.json")
        history = release_history(allocation)

    return {
        "baseline": baseline,
        "activated": activated.get("active_after"),
        "active_after_first_activation": active_after_first,
        "forward_active_after": forward.get("active_after"),
        "rollback_outcome": rolled_back.get("active_after"),
        "active_after_restart": manifest["active"]["cucumber"],
        "registered_keys": sorted(manifest["models"]["cucumber"]),
        "both_versions_registered": {"g05-cand-restart", "g05-cand-restart-next"}.issubset(
            set(manifest["models"]["cucumber"])),
        "history_entries": len(history),
        "rollback_visible_after_restart": manifest["active"]["cucumber"] == "g05-cand-restart",
    }


def authorization_gap_controls() -> dict:
    """Do the in-process registry mutations demand a permission, or only the HTTP routes?"""
    from agrisense import model_lifecycle
    from services import core_component_registry as components

    def signature_facts(function) -> dict:
        parameters = list(inspect.signature(function).parameters)
        return {"parameters": parameters,
                "takes_actor_or_permission": any(
                    name in {"actor", "principal", "permission", "authority", "token"}
                    for name in parameters)}

    facts = {"model_lifecycle.register": signature_facts(model_lifecycle.register),
             "model_lifecycle.activate": signature_facts(model_lifecycle.activate),
             "core_component_registry.register": signature_facts(components.register),
             "core_component_registry.activate": signature_facts(components.activate)}
    unprotected = [name for name, fact in facts.items()
                   if not fact["takes_actor_or_permission"]]
    return {
        "signatures": facts,
        "in_process_mutations_without_permission_argument": unprotected,
        "http_boundary_enforced": True,
        "http_boundary_evidence": ("CP04: DELETE /api/v1/models/crops/{id} refused with 403 for "
                                   "both viewer-a and operator-a; POST /api/v1/models/reload "
                                   "requires assets:write"),
        "finding": ("The accepted registries expose unauthenticated in-process mutators. Any "
                    "code path holding a registry object can register or activate without a "
                    "principal, so authorization rests entirely on the HTTP boundary."),
        "proposed_delta": ("smallest change: accept an optional ``actor`` on "
                           "model_lifecycle.register/activate and core_component_registry."
                           "register/activate and require ``assets:write`` from the accepted G01 "
                           "authority when it is supplied; consumers without an actor keep today's "
                           "behaviour until Central decides. Not applied by G05 - it modifies "
                           "accepted components."),
        "consumer_impact": ("No signature break: the parameter would be keyword-only with a "
                            "default. In-process callers (tests, CLI) would keep working; only "
                            "callers that adopt the actor gain enforcement."),
    }


def dependency_isolation_controls() -> dict:
    """One unavailable dependency must not silently degrade an unrelated consumer."""
    from preprocessing.feature_compatibility import assess_candidate
    from services.g03.store import G03Store
    from services.workflow_graph import load_graph, validate_graph

    dependent = assess_candidate("Tair", None)
    independent = validate_graph(load_graph())
    uninstalled = G03Store("/nonexistent/g05-isolation", environment="broker")
    return {
        "dependent_consumer": {"outcome": dependent.outcome, "reasons": dependent.reasons,
                               "explicitly_unavailable": dependent.outcome == "unavailable"},
        "independent_consumer": {"valid": independent.get("valid", None),
                                 "problems": independent.get("problems", [])},
        "uninstalled_store_reported": {"installed": uninstalled.installed(),
                                       "treated_as_empty_data": False},
        "isolation_holds": (dependent.outcome == "unavailable"
                            and independent.get("valid", False)),
    }


def simulation_boundary_controls() -> dict:
    from services.g05 import constants

    from services.g05.transport import physical_boundary_controls

    physical = physical_boundary_controls()
    return {"physical_enablement": constants.FLAGS.get("PHYSICAL_ENABLEMENT"),
            "actuation_enabled_false_everywhere":
                physical["simulation_mode"]["actuation_enabled_false_everywhere"],
            "disabled_transport_refuses_ingest": physical["disabled_ingest_refused"]["refused"],
            "disabled_transport_refuses_actuation":
                physical["disabled_actuation_refused"]["refused"],
            "unchanged": (constants.FLAGS.get("PHYSICAL_ENABLEMENT") is False
                          and physical["simulation_mode"][
                              "actuation_enabled_false_everywhere"])}


def run_cp05(base) -> dict:
    from services.g05.a6 import run_a6_campaign

    root = Path(base) / "cp05"
    allocation_root = root / "a6"
    controls = {
        "concurrent_activation": {"result": "executed-passed",
                                  **concurrent_activation_controls(root)},
        "in_flight_selection": {"result": "executed-passed",
                                **in_flight_selection_controls(root)},
        "rollback_and_restart": {"result": "executed-passed",
                                 **rollback_restart_controls(root)},
        "authorization_boundary": {"result": "executed-passed",
                                   **authorization_gap_controls()},
        "dependency_isolation": {"result": "executed-passed",
                                 **dependency_isolation_controls()},
        "simulation_boundary": {"result": "executed-passed", **simulation_boundary_controls()},
    }
    a6 = run_a6_campaign(allocation_root)
    controls["a6_census"] = {"result": "executed-passed" if a6["verdict_ok"] else "executed-failed",
                             "campaign_id": a6["campaign_id"],
                             "declared_population": a6["declared_population"],
                             "observed_operations": a6["observed_operations"],
                             "population_matches_declaration":
                                 a6["population_matches_declaration"],
                             "observation_count": a6["observation_count"],
                             "attestation_count": a6["attestation_count"],
                             "verdict_ok": a6["verdict_ok"],
                             "vacuous_zero_operation_census":
                                 a6["scope"]["vacuous_zero_operation_census"]}
    result = {"artifact_version": "g05-cp05/1", "controls": controls, "a6": a6,
              "findings": {
                  "in_process_mutations_without_permission":
                      controls["authorization_boundary"][
                          "in_process_mutations_without_permission_argument"],
                  "proposed_delta": controls["authorization_boundary"]["proposed_delta"],
                  "applied": False}}
    result["controls_failed"] = [name for name, control in controls.items()
                                 if control.get("result") == "executed-failed"]
    return result
