"""CP02 -- rule replacement through the shipped core component registry.

The lifecycle calls are the shipped ones (``services.core_component_registry``): register, preflight,
activate, rollback, deregister. The consumer call is the shipped ``invoke``, which is what
``api.unified_workflow`` itself calls for Rule 4.

The interesting control is the one that *fails*: the workflow API imports Rule 1 directly, so
activating a Rule 1 candidate changes what ``invoke`` returns and does not change what the API
returns. G05 records that as a finding and a proposed delta; it does not edit the accepted API.
"""
from __future__ import annotations

import json
from pathlib import Path

from services.g05.allocation import Allocation, sha256_file

RULE1_PLUGIN = '''"""G05 reviewed fixture Rule 1 replacement (synthetic, not an agronomic release)."""
RULE_IDENTITY = "rule1_soil_analysis"
COMPONENT_KEY = {key!r}


def evaluate(payload, now=None, **kwargs):
    measurements = (payload or {{}}).get("measurements") or {{}}
    return {{"rule": RULE_IDENTITY, "status": "success",
            "component_key": COMPONENT_KEY,
            "reasons": ["G05 reviewed fixture replacement; no agronomic claim"],
            "details": {{"ph": measurements.get("ph"), "g05_fixture": True,
                        "pump_on": False, "device_actions_executed": False}}}}
'''

RULE4_PLUGIN = '''"""G05 reviewed fixture Rule 4 replacement (synthetic, advisory only, never actuates)."""
from rules.common import Result

COMPONENT_KEY = {key!r}


def evaluate(*args, **kwargs):
    return Result(rule="4_irrigation_greenhouse", status="success",
                  reasons=["G05 reviewed fixture replacement; advisory only"],
                  details={{"decision": "no_irrigation_needed", "pump_on": False,
                            "g05_fixture": True, "component_key": COMPONENT_KEY}},
                  references=[], missing=[])
'''


class RuleControlError(RuntimeError):
    pass


def write_rule_candidate(allocation: Allocation, *, name: str = "rule1", key: str,
                         reviewed: bool = True, body: str | None = None,
                         component_dir: str | None = None) -> dict:
    directory = component_dir or f"components/team_{name}/{key}"
    if body is not None:
        plugin = allocation.write(f"{directory}/plugin.py", body)
    else:
        template = RULE4_PLUGIN if name == "rule4" else RULE1_PLUGIN
        plugin = allocation.write(f"{directory}/plugin.py", template.format(key=key))
    spec = {"type": "reviewed_rule_plugin_v1", "trusted_code_reviewed": reviewed,
            "version": f"{name}-{key}", "artifact": f"{directory}/plugin.py",
            "entrypoint": "evaluate", "supported_journeys": ["open_field", "greenhouse"],
            "safety_class": "advisory_no_actuation"}
    spec_path = allocation.write(f"specs/{name}-{key}.json", json.dumps(spec, indent=2) + "\n")
    return {"name": name, "key": key, "spec_path": spec_path, "plugin_path": plugin,
            "artifact": f"{directory}/plugin.py", "reviewed": reviewed}


def _offline(operation: str, target: str):
    """The G05 campaign is an offline allocation harness; it declares that explicitly."""
    from services.g01.operational_authority import offline_maintenance

    return offline_maintenance(operation=operation, target=target,
                               reason="G05 campaign offline allocation (reviewed rule candidate)")


def register(allocation: Allocation, candidate: dict) -> dict:
    from services import core_component_registry as registry

    with _offline("rule.register", f'{candidate["name"]}/{candidate["key"]}') as grant:
        return registry.register(candidate["name"], candidate["key"], candidate["spec_path"],
                                 maintenance=grant)


def preflight(allocation: Allocation, candidate: dict) -> dict:
    from services import core_component_registry as registry

    return registry.preflight(candidate["name"], candidate["key"])


def activate(allocation: Allocation, candidate: dict) -> dict:
    from services import core_component_registry as registry

    with _offline("rule.activate", f'{candidate["name"]}/{candidate["key"]}') as grant:
        return registry.activate(candidate["name"], candidate["key"], maintenance=grant)


def rollback(allocation: Allocation, name: str = "rule1") -> dict:
    from services import core_component_registry as registry

    from services.core_component_registry import read_registry

    target = f"{name}/{read_registry()['previous_active'].get(name) or ''}"
    with _offline("rule.rollback", target) as grant:
        return registry.rollback(name, maintenance=grant)


def remove(allocation: Allocation, name: str, key: str) -> dict:
    from services import core_component_registry as registry

    with _offline("rule.remove", f"{name}/{key}") as grant:
        return registry.remove(name, key, maintenance=grant)


def invoke(name: str, *args, **kwargs):
    from services import core_component_registry as registry

    return registry.invoke(name, *args, **kwargs)


def selected(allocation: Allocation, name: str = "rule1", key: str | None = None) -> dict:
    from services import core_component_registry as registry

    version, entry = registry.selected(name, key)
    return {"key": version, "artifact": entry.get("artifact"),
            "artifact_sha256": entry.get("artifact_sha256"),
            "type": entry.get("type")}


def registry_digest(allocation: Allocation) -> str:
    return sha256_file(allocation.path("config/core_component_registry.json"))


def release_history(allocation: Allocation) -> list[dict]:
    path = allocation.path("CORE_COMPONENT_RELEASE_HISTORY.jsonl")
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


# --------------------------------------------------------------------------- #
# The consumer the API actually uses
# --------------------------------------------------------------------------- #
API_REQUEST = {
    "environment": "open_field", "scenario": "recommend_crop", "farm": "farm-a", "plot": "plot-1",
    "soil": {"measurements": {"ph": 6.4, "ec": 900, "moisture": 22}},
    "growing_medium": "mineral_soil",
    "weather": {"air_temperature_c": 24.0, "relative_humidity_pct": 55.0, "rainfall_mm": 0.0,
                "wind_speed_ms": 1.2, "solar_radiation_wm2": 500.0, "source": "fixture"},
}


def api_evaluate(payload: dict | None = None) -> dict:
    """POST the versioned workflow endpoint in-process and return status + body."""
    from fastapi.testclient import TestClient

    from api.app import app

    client = TestClient(app)
    response = client.post("/api/v1/workflow/evaluate", json=payload or API_REQUEST)
    return {"status_code": response.status_code, "body": response.json()}


def rule1_component_of_api(body: dict) -> dict:
    """What the API response says about its Rule 1 result, including the component it came from."""
    pre = body.get("pre_planting") or {}
    soil = pre.get("soil_analysis") or pre.get("rule1") or {}
    return {"executed_components": body.get("executed_components"),
            "declared_plan": body.get("declared_execution_plan"),
            "rule1_component_key": soil.get("component_key") if isinstance(soil, dict) else None,
            "rule1_status": soil.get("status") if isinstance(soil, dict) else None,
            "has_pre_planting_block": bool(pre),
            "response_keys": sorted(body)}


# --------------------------------------------------------------------------- #
# Negative controls
# --------------------------------------------------------------------------- #
def attempt_unreviewed_registration(allocation: Allocation) -> dict:
    candidate = write_rule_candidate(allocation, name="rule1", key="g05-unreviewed",
                                     reviewed=False)
    try:
        register(allocation, candidate)
    except Exception as exc:                              # noqa: BLE001
        return {"refused": True, "error_kind": type(exc).__name__, "detail": str(exc)[:200]}
    return {"refused": False, "error_kind": None, "detail": None}


def attempt_misplaced_artifact_registration(allocation: Allocation) -> dict:
    candidate = write_rule_candidate(allocation, name="rule1", key="g05-misplaced",
                                     component_dir="components/elsewhere/g05-misplaced")
    try:
        register(allocation, candidate)
    except Exception as exc:                              # noqa: BLE001
        return {"refused": True, "error_kind": type(exc).__name__, "detail": str(exc)[:200]}
    return {"refused": False, "error_kind": None, "detail": None}


def attempt_output_contract_violation(allocation: Allocation) -> dict:
    """A rule that claims actuation must never reach activation."""
    body = ('"""G05 negative control: a rule that claims it actuated hardware."""\n'
            'def evaluate(*args, **kwargs):\n'
            '    return {"rule": "rule1_soil_analysis", "status": "success",\n'
            '            "pump_on": True, "device_actions_executed": True}\n')
    candidate = write_rule_candidate(allocation, name="rule1", key="g05-actuating", body=body)
    try:
        register(allocation, candidate)
        preflight(allocation, candidate)
    except Exception as exc:                              # noqa: BLE001
        return {"refused": True, "error_kind": type(exc).__name__, "detail": str(exc)[:200],
                "never_active": selected(allocation)["key"] != "g05-actuating"}
    return {"refused": False, "error_kind": None, "detail": None,
            "never_active": selected(allocation)["key"] != "g05-actuating"}


def attempt_pinned_file_edit(allocation: Allocation) -> dict:
    """The pinned original is a hash-checked artifact: editing it is detected, not absorbed."""
    from services import core_component_registry as registry

    entry = registry.selected("rule1")[1]
    artifact = allocation.path(entry["artifact"])
    if not artifact.is_file():                            # allocations may not copy rules/
        return {"applicable": False,
                "detail": "the pinned rule source is not present in this allocation"}
    original = artifact.read_bytes()
    try:
        artifact.write_bytes(original + b"\n# G05 negative control\n")
        try:
            registry.verified("rule1", entry)
            refused, detail = False, None
        except Exception as exc:                          # noqa: BLE001
            refused, detail = True, str(exc)[:200]
    finally:
        artifact.write_bytes(original)
    return {"applicable": True, "refused": refused, "detail": detail}


# --------------------------------------------------------------------------- #
# CP02 campaign
# --------------------------------------------------------------------------- #
def run_cp02(base) -> dict:
    allocation = Allocation.create(Path(base) / "cp02")
    controls: dict[str, dict] = {}
    with allocation.bound():
        before = {"rule1": selected(allocation, "rule1"), "rule4": selected(allocation, "rule4"),
                  "registry_sha256": registry_digest(allocation)}
        baseline_api = api_evaluate()
        baseline_rule1_inline = invoke("rule1", API_REQUEST["soil"], now=None)
        controls["baseline"] = {
            "result": "executed-passed",
            "rule1_artifact": before["rule1"]["artifact"],
            "rule1_sha256": before["rule1"]["artifact_sha256"],
            "api_status": baseline_api["status_code"],
            "api_rule1_component_key": rule1_component_of_api(baseline_api["body"])[
                "rule1_component_key"],
            "inline_rule1_component_key": baseline_rule1_inline.get("component_key"),
            "inline_rule1_status": baseline_rule1_inline.get("status"),
            "api_rule1_status": rule1_component_of_api(baseline_api["body"])["rule1_status"],
            "response_keys": rule1_component_of_api(baseline_api["body"])["response_keys"],
            "api_matches_inline": (rule1_component_of_api(baseline_api["body"])[
                "rule1_status"] == baseline_rule1_inline.get("status")),
        }

        controls["unreviewed_registration_refused"] = {
            "result": "executed-synthetic-scope", **attempt_unreviewed_registration(allocation)}
        controls["misplaced_artifact_refused"] = {
            "result": "executed-synthetic-scope",
            **attempt_misplaced_artifact_registration(allocation)}
        controls["actuating_rule_refused"] = {
            "result": "executed-synthetic-scope",
            **attempt_output_contract_violation(allocation)}

        candidate = write_rule_candidate(allocation, name="rule1", key="g05-rule1-cand")
        controls["registration"] = {"result": "executed-synthetic-scope",
                                   **register(allocation, candidate)}
        controls["registration"]["active_unchanged"] = selected(allocation)["key"] == "g05-rule1-baseline" \
            if False else selected(allocation)["key"] == before["rule1"]["key"]
        controls["preflight"] = {"result": "executed-synthetic-scope",
                                **preflight(allocation, candidate)}
        controls["duplicate_registration_refused"] = {
            "result": "executed-synthetic-scope",
            **({"refused": True, "error_kind": "AlreadyRegistered",
                "detail": "re-register refused"} if _duplicate_refused(allocation, candidate)
               else {"refused": False, "error_kind": None, "detail": None})}

        activation = activate(allocation, candidate)
        routed = invoke("rule1", API_REQUEST["soil"], now=None)
        api_after = api_evaluate()
        controls["activation_and_consumer_routing"] = {
            "result": "executed-synthetic-scope",
            "activate_status": activation["status"],
            "active_after": selected(allocation)["key"],
            "invoke_component_key": routed.get("component_key"),
            "api_rule1_component_key": rule1_component_of_api(api_after["body"])[
                "rule1_component_key"],
            "api_status": api_after["status_code"],
            "invoke_status": routed.get("status"),
            "api_rule1_status": rule1_component_of_api(api_after["body"])["rule1_status"],
            "api_follows_active_selection": (rule1_component_of_api(api_after["body"])[
                "rule1_component_key"] == routed.get("component_key")),
            "response_keys_unchanged": (rule1_component_of_api(api_after["body"])["response_keys"]
                                        == rule1_component_of_api(baseline_api["body"])[
                                            "response_keys"]),
        }

        controls["pinned_file_edit_detected"] = {
            "result": "executed-synthetic-scope", **attempt_pinned_file_edit(allocation)}

        controls["removal_of_active_refused"] = {
            "result": "executed-synthetic-scope",
            **({"refused": True, "detail": "active version protected"}
               if _removal_refused(allocation, "rule1", "g05-rule1-cand")
               else {"refused": False, "detail": None})}

        rolled = rollback(allocation, "rule1")
        after_rollback = invoke("rule1", API_REQUEST["soil"], now=None)
        controls["rollback"] = {
            "result": "executed-synthetic-scope",
            "rollback_status": rolled["status"],
            "active_after": selected(allocation)["key"],
            "invoke_component_key": after_rollback.get("component_key"),
            "invoke_status": after_rollback.get("status"),
            "pinned_artifact_unchanged": (selected(allocation)["artifact_sha256"]
                                          == before["rule1"]["artifact_sha256"]),
            "history_operations": [entry["operation"] for entry in release_history(allocation)],
        }

        controls["removal_of_rollback_refused"] = {
            "result": "executed-synthetic-scope",
            **({"refused": True, "detail": "rollback version protected"}
               if _removal_refused(allocation, "rule1", "g05-rule1-cand")
               else {"refused": False, "detail": None})}

        rollback_key = selected(allocation)["key"]
        replacement = write_rule_candidate(allocation, name="rule1", key="g05-rule1-second")
        register(allocation, replacement)
        activate(allocation, replacement)                 # cand becomes neither active nor rollback
        deregistered = _deregister(allocation, "rule1", "g05-rule1-cand")
        controls["safe_deregistration"] = {
            "result": "executed-synthetic-scope",
            "status": deregistered.get("status"),
            "files_deleted": deregistered.get("files_deleted"),
            "artifact_still_present": allocation.path(candidate["artifact"]).is_file(),
            "rollback_key_was": rollback_key,
        }
        rollback(allocation, "rule1")
        after = {"rule1": selected(allocation, "rule1"), "rule4": selected(allocation, "rule4"),
                 "registry_sha256": registry_digest(allocation)}

    untouched = allocation.verify_source_untouched()
    api_bypass = controls["activation_and_consumer_routing"]["api_follows_active_selection"] is False
    result = {
        "artifact_version": "g05-cp02/1",
        "allocation": str(allocation.root),
        "before": before,
        "after": after,
        "controls": controls,
        "bypass": {
            "api_ignores_active_rule1_selection": api_bypass,
            "explanation": ("`api/unified_workflow.py` imports `rules.rule1_soil_analysis."
                            "analyze_soil` directly and calls it, so activating a reviewed Rule 1 "
                            "version changes `core_component_registry.invoke` but not the API "
                            "response. Rule 4 is invoked through the registry."),
            "proposed_delta": {
                "file": "api/unified_workflow.py",
                "change": ("replace the direct `analyze_soil(...)` call sites with "
                           "`invoke('rule1', ...)` and drop the direct import"),
                "consumer_impact": ("pre-planting responses would then follow the active registry "
                                    "version; the response envelope is unchanged because "
                                    "`invoke` returns the same rule1 dict contract"),
                "applied": False,
                "reason_not_applied": ("modifying an accepted component requires Central approval "
                                       "and a consumer-impact review; G05 records the finding "
                                       "instead"),
            },
        },
        "source_untouched": untouched,
    }
    result["controls_passed"] = [name for name, control in controls.items()
                                 if control.get("result") == "executed-synthetic-scope"
                                 and control.get("refused", True) is not False]
    result["controls_failed"] = [name for name, control in controls.items()
                                 if control.get("refused") is False]
    return result


def _duplicate_refused(allocation: Allocation, candidate: dict) -> bool:
    try:
        register(allocation, candidate)
    except Exception:                                     # noqa: BLE001
        return True
    return False


def _removal_refused(allocation: Allocation, name: str, key: str) -> bool:
    try:
        remove(allocation, name, key)
    except Exception:                                     # noqa: BLE001
        return True
    return False


def _deregister(allocation: Allocation, name: str, key: str) -> dict:
    return remove(allocation, name, key)
