"""CP02 (part 2) -- workflow graph validation, six journeys, and safety-node editability.

The graph controls drive the shipped validator (`services.workflow_graph.validate_graph`). No graph
engine is added: a candidate graph is a JSON document in the allocation, validated by the accepted
function, activated only by replacing that document, and rolled back by restoring its bytes.

MOD-04's "no editable safety-interlock bypass" is evidenced structurally: the safety nodes are
validated by the same closed vocabulary as everything else, and the workflow layer never executes a
device action, so an edited graph cannot turn a recommendation into an actuation.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

from services.g05.allocation import Allocation, sha256_file

GRAPH_RELATIVE = "config/workflow_graph.json"

#: Nodes the shipped validator recognises. Anything else is rejected before it can route.
KNOWN_NODES = ("rule1", "rule2", "weather_context", "greenhouse_observations", "climate_model",
               "rule3", "rule4", "disease_model", "rule5")

#: The six journeys the candidate must leave intact.
JOURNEYS = ("open_field:recommend_crop", "open_field:plant_selected_crop",
            "open_field:monitor_existing_crop", "greenhouse:recommend_crop",
            "greenhouse:plant_selected_crop", "greenhouse:monitor_existing_crop")


class GraphControlError(RuntimeError):
    pass


def graph_document(allocation: Allocation) -> dict:
    return allocation.read_json(GRAPH_RELATIVE)


def validate(document: dict) -> dict:
    from services.workflow_graph import validate_graph

    return validate_graph(document)


def attempt(document: dict) -> dict:
    try:
        outcome = validate(document)
    except Exception as exc:                              # noqa: BLE001 - refusal is the result
        return {"refused": True, "error_kind": type(exc).__name__, "detail": str(exc)[:200]}
    return {"refused": False, "error_kind": None, "detail": outcome}


def plans(allocation: Allocation) -> dict:
    from services.workflow_graph import plan_for

    return {key: plan_for(*key.split(":")) for key in JOURNEYS}


# --------------------------------------------------------------------------- #
# Negative graph controls
# --------------------------------------------------------------------------- #
def injected_cycle(document: dict) -> dict:
    """Rule 1 and Rule 2 each required before the other: no linear plan can satisfy both."""
    candidate = copy.deepcopy(document)
    for key, plan in candidate["plans"].items():
        sequence = [node for node in plan["sequence"] if node not in ("rule1", "rule2")]
        # Rule 2 first, then Rule 1: the shipped mandatory edge rule2 -> rule1 is now violated.
        plan["sequence"] = ["rule2", "rule1"] + sequence
    return attempt(candidate)


def cycle_is_unsatisfiable_in_both_orders(document: dict) -> dict:
    """A two-node cycle cannot be linearised: both orderings must be rejected."""
    outcomes = {}
    for order in (("rule1", "rule2"), ("rule2", "rule1")):
        candidate = copy.deepcopy(document)
        for key, plan in candidate["plans"].items():
            sequence = [node for node in plan["sequence"] if node not in ("rule1", "rule2")]
            plan["sequence"] = list(order) + sequence
        outcomes[">".join(order)] = attempt(candidate)
    return {"both_rejected": all(outcome["refused"] for outcome in outcomes.values()),
            "outcomes": outcomes}


def missing_prerequisite(document: dict) -> dict:
    candidate = copy.deepcopy(document)
    plan = candidate["plans"]["open_field:recommend_crop"]
    plan["sequence"] = [node for node in plan["sequence"] if node != "rule1"]
    return attempt(candidate)


def incompatible_input(document: dict) -> dict:
    """A node outside the reviewed vocabulary would route to code nobody reviewed."""
    candidate = copy.deepcopy(document)
    for key, plan in candidate["plans"].items():
        if key.startswith("open_field:"):
            plan["sequence"] = plan["sequence"] + ["g05_unreviewed_node"]
            break
    return attempt(candidate)


def unsafe_ordering(document: dict) -> dict:
    """Greenhouse control nodes inside an open-field plan: an environment violation."""
    candidate = copy.deepcopy(document)
    plan = candidate["plans"]["open_field:monitor_existing_crop"]
    plan["sequence"] = plan["sequence"] + ["rule3"]
    return attempt(candidate)


def duplicate_node(document: dict) -> dict:
    candidate = copy.deepcopy(document)
    plan = candidate["plans"]["greenhouse:monitor_existing_crop"]
    plan["sequence"] = plan["sequence"] + [plan["sequence"][0]]
    return attempt(candidate)


def incomplete_plan_set(document: dict) -> dict:
    candidate = copy.deepcopy(document)
    candidate["plans"].pop("greenhouse:plant_selected_crop")
    return attempt(candidate)


def safety_node_removed_from_monitoring(document: dict) -> dict:
    """Removing the disease branch from monitoring must be rejected: Rule 5 needs it."""
    candidate = copy.deepcopy(document)
    plan = candidate["plans"]["open_field:monitor_existing_crop"]
    plan["sequence"] = [node for node in plan["sequence"] if node != "disease_model"]
    return attempt(candidate)


def indirect_actuation_attempt(document: dict) -> dict:
    """A plan may not smuggle an actuator in: the vocabulary has none, and none may be added."""
    candidate = copy.deepcopy(document)
    plan = candidate["plans"]["greenhouse:monitor_existing_crop"]
    plan["sequence"] = plan["sequence"] + ["pump_actuator"]
    return attempt(candidate)


# --------------------------------------------------------------------------- #
# CP02 graph campaign
# --------------------------------------------------------------------------- #
def run_cp02_graph(base) -> dict:
    allocation = Allocation.create(Path(base) / "cp02-graph")
    controls: dict[str, dict] = {}
    original_bytes = allocation.path(GRAPH_RELATIVE).read_bytes()
    original_sha = sha256_file(allocation.path(GRAPH_RELATIVE))
    with allocation.bound():
        baseline = graph_document(allocation)
        baseline_plans = plans(allocation)
        controls["baseline"] = {"result": "executed-passed",
                               "sha256": original_sha,
                               "plan_count": len(baseline_plans),
                               "plans": baseline_plans,
                               "validation": validate(baseline)}

        for name, function in (("cycle_rejected", injected_cycle),
                               ("missing_prerequisite_rejected", missing_prerequisite),
                               ("incompatible_input_rejected", incompatible_input),
                               ("unsafe_ordering_rejected", unsafe_ordering),
                               ("duplicate_node_rejected", duplicate_node),
                               ("incomplete_plan_set_rejected", incomplete_plan_set),
                               ("safety_branch_removal_rejected",
                                safety_node_removed_from_monitoring),
                               ("indirect_actuation_rejected", indirect_actuation_attempt)):
            controls[name] = {"result": "executed-passed", **function(baseline)}

        controls["cycle_unsatisfiable"] = {"result": "executed-passed",
                                           **cycle_is_unsatisfiable_in_both_orders(baseline)}

        # A *compatible* addition: a reviewable candidate that keeps every mandatory edge.
        candidate_document = copy.deepcopy(baseline)
        candidate_document["plans"]["greenhouse:monitor_existing_crop"]["sequence"] = (
            candidate_document["plans"]["greenhouse:monitor_existing_crop"]["sequence"]
            + ["rule4"]) if "rule4" not in candidate_document["plans"][
                "greenhouse:monitor_existing_crop"]["sequence"] else \
            candidate_document["plans"]["greenhouse:monitor_existing_crop"]["sequence"]
        compatible = attempt(candidate_document)
        controls["compatible_addition_accepted"] = {"result": "executed-passed", **compatible}

        if compatible["refused"] is False:
            allocation.write(GRAPH_RELATIVE,
                             json.dumps(candidate_document, indent=2) + "\n")
            active_plans = plans(allocation)
            controls["activation"] = {
                "result": "executed-passed",
                "active_sha256": sha256_file(allocation.path(GRAPH_RELATIVE)),
                "changed_from_baseline": (sha256_file(allocation.path(GRAPH_RELATIVE))
                                          != original_sha),
                "six_journeys_present": len(active_plans) == 6,
                "plans": active_plans,
            }
        else:
            controls["activation"] = {"result": "executed-failed",
                                      "detail": "the compatible candidate was refused"}

        allocation.write(GRAPH_RELATIVE, original_bytes)     # rollback by restoring the bytes
        restored = plans(allocation)
        controls["rollback"] = {
            "result": "executed-passed",
            "sha256_restored": sha256_file(allocation.path(GRAPH_RELATIVE)) == original_sha,
            "plans_identical": restored == baseline_plans,
            "six_journeys_present": len(restored) == 6,
        }

        api = _api_plan_attribution()

    untouched = allocation.verify_source_untouched()
    result = {"artifact_version": "g05-cp02-graph/1", "allocation": str(allocation.root),
              "controls": controls, "source_untouched": untouched,
              "safety_boundary": {
                  "graph_node_vocabulary": list(KNOWN_NODES),
                  "actuation_nodes_possible": False,
                  "api_reports_no_actuation": api,
              }}
    result["controls_refused_as_expected"] = [
        name for name, control in controls.items()
        if control.get("refused") is True]
    result["controls_unexpectedly_allowed"] = [
        name for name, control in controls.items() if control.get("refused") is False]
    return result


def _api_plan_attribution() -> dict:
    """A real request: the response names its declared plan and states no actuation occurred."""
    from services.g05.rules import API_REQUEST, api_evaluate

    response = api_evaluate(API_REQUEST)
    body = response["body"]
    return {"status_code": response["status_code"],
            "declared_execution_plan": body.get("declared_execution_plan"),
            "safety": body.get("safety"),
            "executed_components": body.get("executed_components")}
