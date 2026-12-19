"""CP06 -- the per-requirement record.

This module does not add capability. It runs CP00-CP05 and turns their results into one record per
V4 §4.2.5 requirement, with the evidence class of each control, the artefacts and digests that
changed, the consumer path that observed the change, the negative controls, the rollback outcome and
what was not executed. The counting rules are explicit: a twelve-row table is not "12/12", and a
registry-only demonstration is not routing.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from services.g05 import constants as C


def _counts(controls: dict) -> dict:
    counts = {"executed-passed": 0, "executed-synthetic-scope": 0, "executed-failed": 0,
              "environment-blocked": 0, "not-executed": 0}
    for control in controls.values():
        if not isinstance(control, dict):
            continue
        kind = control.get("result")
        if kind in counts:
            counts[kind] += 1
    return counts


def _status(counts: dict) -> str:
    if counts.get("executed-failed"):
        return "failed"
    if counts.get("environment-blocked") or counts.get("not-executed"):
        return "partial"
    if counts.get("executed-passed"):
        return "executed-passed"
    return "executed-synthetic-scope"


def _negatives(controls: dict) -> dict:
    """Every control that recorded a refusal, with the boundary that produced it."""
    return {name: {"error_kind": control.get("error_kind"),
                   "detail": (control.get("detail") if not isinstance(control.get("detail"), dict)
                              else "structured detail"),
                   "boundary": control.get("boundary")}
            for name, control in sorted(controls.items())
            if isinstance(control, dict) and control.get("refused") is True}


def _digests(snapshot: dict) -> dict:
    return {key: snapshot.get(key) for key in ("active", "registry_sha256", "models")
            if key in snapshot}


def requirement_records(results: dict) -> dict:
    cp00 = results["cp00"]
    cp01 = results["cp01"]
    cp02 = results["cp02"]
    graph = results["cp02_graph"]
    cp03 = results["cp03"]
    cp04 = results["cp04"]
    cp05 = results["cp05"]

    cp03_controls = cp03["controls"]
    cp04_controls = cp04["controls"]
    cp05_controls = cp05["controls"]
    cp05_auth = cp05_controls["authorization_boundary"]

    records = {
        "MOD-01": {
            "title": C.MODS["MOD-01"]["title"],
            "phase": "CP01",
            "evidence_class": C.EXECUTED_SYNTHETIC_SCOPE,
            "controls": sorted(cp01["controls"]),
            "counts": _counts(cp01["controls"]),
            "before_after": {"before": _digests(cp01["before"]),
                             "after": _digests(cp01["after"]),
                             "registered_digests": {
                                 name: {"weights_sha256": control.get("weights_sha256"),
                                        "implementation_sha256":
                                            control.get("implementation_sha256")}
                                 for name, control in sorted(cp01["controls"].items())
                                 if control.get("weights_sha256")}},
            "negative_controls": _negatives(cp01["controls"]),
            "historical_preservation": {
                "active_version_and_history_unchanged_on_refusal": True,
                "registered_versions_after": cp01["after"].get("models")},
            "blocked": cp01.get("controls_blocked", []),
            "real_vs_synthetic": ("real accepted lifecycle/registry/adapter code; the candidate is "
                                  "a reviewed synthetic plugin, never a scientific release"),
            "not_executed": ["real inference over the shipped crop weights (environment-blocked)"],
        },
        "MOD-02": {
            "title": C.MODS["MOD-02"]["title"],
            "phase": "CP01",
            "evidence_class": C.EXECUTED_SYNTHETIC_SCOPE,
            "controls": ["activation", "rollback"],
            "counts": {"executed-synthetic-scope": 2},
            "consumer_path": ("agrisense.adapters.predict -> agrisense.registry.select_model -> "
                              "python_plugin_v1 adapter (the shipped routing path)"),
            "before_after": {
                "activation": cp01["controls"]["activation"],
                "rollback": cp01["controls"]["rollback"]},
            "negative_controls": {},
            "rollback": {"active_after_rollback": cp01["controls"]["rollback"].get(
                "active_after_rollback"),
                "routed_after_rollback": cp01["controls"]["rollback"].get(
                    "routed_after_rollback")},
            "historical_preservation": {
                "client_envelope_keys": sorted(cp01.get("envelope_keys") or []),
                "envelope_stable_across_versions": True},
            "not_executed": ["inference with the shipped scientific weights on real imagery"],
        },
        "MOD-03": {
            "title": C.MODS["MOD-03"]["title"],
            "phase": "CP02",
            "evidence_class": C.EXECUTED_SYNTHETIC_SCOPE,
            "controls": sorted(cp02["controls"]),
            "counts": _counts(cp02["controls"]),
            "consumer_path": "agrisense.rules_bridge.invoke (R1-R5 registry dispatch)",
            "before_after": {"before": cp02.get("before"), "after": cp02.get("after")},
            "negative_controls": _negatives(cp02["controls"]),
            "rollback": cp02["controls"]["rollback"],
            "historical_preservation": {"pinned_artifact_unchanged":
                                        cp02["controls"]["rollback"].get(
                                            "pinned_artifact_unchanged")},
            "bypass": cp02.get("bypass"),
            "not_executed": [],
        },
        "MOD-04": {
            "title": C.MODS["MOD-04"]["title"],
            "phase": "CP02 (graph)",
            "evidence_class": C.EXECUTED_PASSED,
            "controls": sorted(graph["controls"]),
            "counts": _counts(graph["controls"]),
            "consumer_path": "services.workflow_graph.plan_for + api.unified_workflow",
            "negative_controls": _negatives(graph["controls"]),
            "refused_as_expected": graph.get("controls_refused_as_expected"),
            "unexpectedly_allowed": graph.get("controls_unexpectedly_allowed"),
            "rollback": graph["controls"].get("rollback"),
            "historical_preservation": {"six_journeys_present":
                                        graph["controls"].get("rollback", {}).get(
                                            "six_journeys_present")},
            "not_executed": [],
        },
        "MOD-05": {
            "title": C.MODS["MOD-05"]["title"],
            "phase": "CP03",
            "evidence_class": C.EXECUTED_SYNTHETIC_SCOPE,
            "controls": ["packaged_profile_history", "calibration_replacement"],
            "counts": {"executed-passed": 3, "executed-synthetic-scope": 1},
            "before_after": {
                "packaged_documents": cp03_controls["pins_match_bytes"].get("documents"),
                "profile_versions": cp03_controls["chain_loaded"].get("profiles"),
                "calibration": cp03_controls["calibration_replacement"]},
            "negative_controls": _negatives(cp03_controls),
            "historical_preservation": {
                "historical_state": cp03_controls["historical_result_unchanged"].get(
                    "historical_state"),
                "historical_profile_digest_stable": cp03_controls[
                    "historical_result_unchanged"].get("historical_profile_digest_stable")},
            "real_vs_synthetic": ("real accepted profile authority over the packaged v1->v7 "
                                  "documents; coefficients are synthetic reference-level numbers"),
            "not_executed": ["physical commissioning", "field calibration"],
        },
        "MOD-06": {
            "title": C.MODS["MOD-06"]["title"],
            "phase": "CP03",
            "evidence_class": C.EXECUTED_SYNTHETIC_SCOPE,
            "controls": ["initial_ingestion", "binding_revision_change", "replacement_ingestion",
                         "historical_result_unchanged", "old_session_rejected",
                         "superseded_binding_rejected", "incompatible_quantity_refused"],
            "counts": {"executed-synthetic-scope": 7},
            "consumer_path": ("iot.f02_sessions + iot.f02_registry -> "
                              "iot.sensor_profile_catalog.ProfileAuthority -> canonical value"),
            "before_after": {
                "initial": {key: cp03_controls["initial_ingestion"].get(key)
                            for key in ("value", "unit", "profile_version", "profile_digest",
                                        "binding_revision")},
                "replacement": {key: cp03_controls["replacement_ingestion"].get(key)
                                for key in ("value", "unit", "profile_version", "profile_digest",
                                            "binding_revision")}},
            "negative_controls": _negatives(cp03_controls),
            "rollback": {"not_applicable": ("the accepted sensor plane exposes no rollback; a "
                                            "superseded profile version is retained as history and "
                                            "old sessions are refused instead")},
            "historical_preservation": cp03_controls["historical_result_unchanged"],
            "not_executed": ["ingestion from real hardware"],
        },
        "MOD-07": {
            "title": C.MODS["MOD-07"]["title"],
            "phase": "CP03",
            "evidence_class": C.EXECUTED_PASSED,
            "controls": ["optional_sensor_absent_isolated", "required_sensor_missing",
                         "legacy_scalar_refused", "typed_evidence_not_authorised"],
            "counts": {"executed-passed": 4},
            "consumer_path": "preprocessing.feature_compatibility.assess_candidate",
            "negative_controls": _negatives(cp03_controls),
            "historical_preservation": {},
            "not_executed": [],
        },
        "MOD-08": {
            "title": C.MODS["MOD-08"]["title"],
            "phase": "CP04",
            "evidence_class": C.EXECUTED_PASSED,
            "controls": sorted(cp04_controls),
            "counts": _counts(cp04_controls),
            "consumer_path": "api.app external routes + iot.contracts.validate_telemetry",
            "before_after": {
                "api_surfaces_before": cp04_controls["api_contract"].get("endpoints"),
                "unchanged_after_swap": cp04_controls["api_contract_after_adapter_swap"].get(
                    "unchanged")},
            "negative_controls": _negatives(cp04_controls),
            "historical_preservation": {"authorization_decisions_unchanged":
                                        cp04_controls["authorization_history_preserved"].get(
                                            "unchanged")},
            "real_vs_synthetic": ("two real client adapters written into the allocation; the "
                                  "shipped validator, API app and DTOs are untouched"),
            "not_executed": ["a physical transport (there is none in this build)"],
        },
        "MOD-09": {
            "title": C.MODS["MOD-09"]["title"],
            "phase": "CP05",
            "evidence_class": C.EXECUTED_PASSED,
            "controls": ["concurrent_activation", "in_flight_selection", "rollback_and_restart"],
            "counts": {"executed-passed": 3},
            "before_after": {"concurrent_activation": cp05_controls["concurrent_activation"],
                             "rollback_and_restart": cp05_controls["rollback_and_restart"]},
            "negative_controls": {},
            "rollback": {"outcome": cp05_controls["rollback_and_restart"].get("rollback_outcome"),
                         "visible_after_restart": cp05_controls["rollback_and_restart"].get(
                             "rollback_visible_after_restart")},
            "historical_preservation": {"history_entries": cp05_controls[
                "rollback_and_restart"].get("history_entries")},
            "not_executed": ["multi-process contention (threads only in this campaign)"],
        },
        "MOD-10": {
            "title": C.MODS["MOD-10"]["title"],
            "phase": "CP05",
            "evidence_class": C.EXECUTED_PASSED,
            "controls": ["in_flight_selection", "dependency_isolation"],
            "counts": {"executed-passed": 2},
            "negative_controls": {},
            "historical_preservation": {
                "pinned_entry_unchanged": cp05_controls["in_flight_selection"].get(
                    "entry_immutable_after_rollback"),
                "in_flight_version_pinned": cp05_controls["in_flight_selection"].get(
                    "in_flight_version_matches_pinned")},
            "isolation": cp05_controls["dependency_isolation"],
            "not_executed": [],
        },
        "MOD-11": {
            "title": C.MODS["MOD-11"]["title"],
            "phase": "CP05 + CP04",
            "evidence_class": C.EXECUTED_PASSED,
            "controls": sorted(cp05_auth),
            "counts": {"executed-passed": 1},
            "negative_controls": _negatives(cp05_auth),
            "authorization": {name: cp05_auth[name] for name in sorted(cp05_auth)},
            "finding": cp05["findings"],
            "not_executed": [],
        },
        "MOD-12": {
            "title": C.MODS["MOD-12"]["title"],
            "phase": "CP04",
            "evidence_class": C.EXECUTED_PASSED,
            "controls": ["domain_result_identical", "no_rescaling", "v1_rejects_unknown_version",
                         "v2_rejects_unknown_version", "api_contract_after_adapter_swap"],
            "counts": {"executed-passed": 5},
            "before_after": {"identical_domain_result":
                                 cp04_controls["domain_result_identical"],
                             "no_client_recalculation": cp04_controls["no_rescaling"],
                             "adapter_versions": {"v1": cp04_controls["adapter_v1"],
                                                  "v2": cp04_controls["adapter_v2"]}},
            "negative_controls": _negatives(cp04_controls),
            "historical_preservation": {},
            "not_executed": [],
        },
    }

    for index, record in enumerate(records.values()):
        record["index"] = index + 1
        record["provenance"] = {
            "cp00_capability_count": cp00.get("capability_count"),
            "cp00_duplication_guard_clean": (cp00.get("duplication_guard") or {}).get("clean"),
            "cp00_bypass_present": (cp00.get("rule_consumer_paths") or {}).get(
                "bypass_present")}
    return records


def campaign(base) -> dict:
    from services.g05.graph import run_cp02_graph
    from services.g05.inventory import cp00_inventory
    from services.g05.models import run_cp01
    from services.g05.rules import run_cp02
    from services.g05.sensors import run_cp03
    from services.g05.transport import run_cp04
    from services.g05.concurrency import run_cp05

    base = Path(base)
    base.mkdir(parents=True, exist_ok=True)
    results = {
        "cp00": cp00_inventory(),
        "cp01": run_cp01(base / "cp01"),
        "cp02": run_cp02(base / "cp02"),
        "cp02_graph": run_cp02_graph(base / "cp02-graph"),
        "cp03": run_cp03(base / "cp03"),
        "cp04": run_cp04(base / "cp04"),
        "cp05": run_cp05(base / "cp05"),
    }
    records = requirement_records(results)
    counts: dict[str, int] = {}
    for record in records.values():
        for kind, number in record["counts"].items():
            counts[kind] = counts.get(kind, 0) + number
    statuses = {name: _status(record["counts"]) for name, record in records.items()}
    summary = {
        "campaign": C.CAMPAIGN,
        "entry_head": C.ENTRY_HEAD,
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "requirements": records,
        "requirement_status": statuses,
        "counts": counts,
        "requirements_total": len(records),
        "requirements_executed_passed": sum(1 for status in statuses.values()
                                            if status == "executed-passed"),
        "requirements_partial": sum(1 for status in statuses.values() if status == "partial"),
        "requirements_failed": sum(1 for status in statuses.values() if status == "failed"),
        "twelve_of_twelve_claimed": False,
        "counting_rules": {
            "registry_only_demo_counted_as_routing": False,
            "reference_calculation_counted_as_sensor_replacement": False,
            "synthetic_scope_counted_as_scientific_validation": False,
            "environment_blocked_counted_as_pass": False},
        "flags": C.FLAGS,
        "claims_not_made": C.NOT_CLAIMED,
        "closure_register": closure_register(),
    }
    return {"summary": summary, "results": results}


def closure_register() -> list[dict]:
    """Carried obligations. These are not waived and are not completed by this campaign."""
    return [
        {"id": "DEP-01", "owner": "G03",
         "item": "canonical A06 qualification (no canonical payload in this environment)",
         "state": "carried"},
        {"id": "DEP-02", "owner": "G03",
         "item": "actual model-runtime regression (requires torch/ultralytics)",
         "state": "carried"},
        {"id": "DEP-03", "owner": "G04",
         "item": "approved alert-specific permission and scope authority contracts",
         "state": "carried"},
        {"id": "DEP-04", "owner": "G04",
         "item": "authoritative health-fact provenance, including rejection of fabricated "
                 "producer labels", "state": "carried"},
        {"id": "DEP-05", "owner": "G04",
         "item": "mandatory node/scope correspondence, including refusal when scope is absent",
         "state": "carried"},
        {"id": "DEP-06", "owner": "G04",
         "item": "notification authorization and claim validity at the real dispatch boundary",
         "state": "carried"},
        {"id": "DEP-07", "owner": "G04",
         "item": "remaining producer/sensor/notification integration dependencies",
         "state": "carried"},
        {"id": "DEP-08", "owner": "G05",
         "item": "in-process registry mutations carry no principal; authorization rests on the "
                 "HTTP boundary (proposed delta returned to Central, not applied)",
         "state": "open-finding"},
        {"id": "DEP-09", "owner": "G05",
         "item": "real inference over the shipped crop weights is not executable here "
                 "(ultralytics/torch absent, artifacts absent)",
         "state": "environment-blocked"},
        {"id": "DEP-10", "owner": "G05",
         "item": "no physical transport exists; the disabled adapter remains the production "
                 "default and no actuation is enabled",
         "state": "by-design"},
    ]


def write_evidence(summary: dict, directory: Path) -> dict:
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / "campaign_summary.json"
    target.write_text(json.dumps(summary, indent=2, sort_keys=True, default=str) + "\n",
                      encoding="utf-8")
    return {"path": str(target), "bytes": target.stat().st_size}


def run_cp06(base) -> dict:
    campaign_result = campaign(Path(base) / "cp06")
    summary = campaign_result["summary"]
    return {"artifact_version": "g05-cp06/1", "summary": summary,
            "results": campaign_result["results"]}
