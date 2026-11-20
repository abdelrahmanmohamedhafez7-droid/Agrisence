"""Gate04 M04: read-only decision trace for the existing six user journeys.

This is a *non-actuating* first slice of decision fusion. It does not fetch data,
run rules, alter crop ranks, infer missing model outputs, or persist a decision.
The existing workflow remains the only executor. Detailed agronomic conflict
resolution and scoped climate inference remain future work.
"""
from __future__ import annotations

from typing import Any


# Explicit mappings prevent "status unknown" being mistaken for success.
_COMPLETED = {"completed", "evaluated", "suitable_per_available", "classified"}
_LIMITED = {"partial_assessment", "needs_adjustment", "provided_unverified", "completed_with_limits"}
_MISSING = {"insufficient_data", "location_required", "stale", "awaiting_leaf_image",
            "awaiting_7in1_soil_sensor_data", "awaiting_six_cadenced_readings"}
_BLOCKED = {"blocked", "blocked_unverified_threshold", "blocked_by_safety"}
_FAILED = {"failed", "provider_unavailable", "invalid", "error"}
_SKIPPED = {"not_requested", "not_applicable", "skipped"}


def _object(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _normalized(raw: Any) -> str:
    if not isinstance(raw, str) or not raw:
        return "insufficient_data"
    if raw in _COMPLETED:
        return "completed"
    if raw in _LIMITED:
        return "completed_with_limits"
    if raw in _MISSING:
        return "insufficient_data"
    if raw in _BLOCKED:
        return "blocked"
    if raw in _FAILED:
        return "failed"
    if raw in _SKIPPED:
        return "skipped"
    # Unknown statuses are not silently treated as successful.
    return "completed_with_limits" if raw in {"healthy", "monitoring_with_disease_result"} else "insufficient_data"


def build_decision_summary(result: dict[str, Any]) -> dict[str, Any]:
    """Summarize *observed* branch outputs without executing anything else.

    Returns an additive, non-persistent v1 summary safe for existing API clients.
    The returned component statuses and reasons are not a new agronomic model.
    """
    if not isinstance(result, dict) or result.get("environment") not in {"open_field", "greenhouse"}:
        raise ValueError("Invalid workflow result for decision fusion")
    scenario = result.get("scenario")
    if scenario not in {"recommend_crop", "plant_selected_crop", "monitor_existing_crop"}:
        raise ValueError("Invalid workflow scenario for decision fusion")
    env = result["environment"]
    components: list[dict[str, str]] = []
    issues: list[dict[str, str]] = []

    def add(name: str, raw: Any, reason: str = "", *, force: str | None = None):
        state = force or _normalized(raw)
        components.append({"component": name, "status": state,
                           "source_status": str(raw) if raw is not None else "missing",
                           "reason": reason or "No additional details supplied"})

    def issue(code: str, explanation: str):
        if not any(e["code"] == code for e in issues):
            issues.append({"code": code, "reason": explanation})

    weather = _object(result.get("weather_context"))
    weather_status = weather.get("status")
    add("external_weather", weather_status, "External weather availability and provenance, not a crop suitability score")
    if weather_status not in {"completed", "provided_unverified"}:
        issue("weather_unavailable_or_unusable", "External weather is missing, stale or unavailable; no weather-dependent suitability conclusion")
    elif weather_status == "provided_unverified":
        issue("weather_user_supplied_unverified", "External weather came from the request, not verified provider telemetry")

    if scenario in {"recommend_crop", "plant_selected_crop"}:
        pre = _object(result.get("pre_planting"))
        rules = _object(pre.get("results"))
        rule1 = _object(rules.get("rule1"))
        rule2 = _object(rules.get("rule2"))
        add("rule1", rule1.get("status"), "Soil measurements and data-quality assessment")
        rule2_raw = rule2.get("status")
        # This release does not include verified soil+weather suitability scoring.
        add("rule2", rule2_raw, "Crop-profile comparison is advisory and not weather-scored",
            force="completed_with_limits" if _normalized(rule2_raw) == "completed" else None)
        if _normalized(rule2_raw) in {"insufficient_data", "failed"}:
            issue("crop_suitability_incomplete", "Rule 2 cannot establish a complete comparable score")
        issue("weather_not_in_crop_score", "Weather context is not yet part of a calibrated integrated crop score")
        for node in ("climate_model", "rule3", "rule4", "disease_model", "rule5"):
            add(node, "not_applicable", "Not executed during pre-planting")
    else:
        soil = _object(result.get("soil_monitoring"))
        soil_status = soil.get("status")
        add("rule1", soil_status, "Monitoring soil reading is optional")
        if soil_status == "awaiting_7in1_soil_sensor_data":
            issue("soil_missing", "No fresh soil data supplied for this monitoring request")
        add("rule2", "not_applicable", "Crop recommendation does not run during existing-crop monitoring")
        environment = _object(result.get("environment_monitoring"))
        environment_status = environment.get("status")
        if env == "open_field":
            for node in ("climate_model", "rule3", "rule4"):
                add(node, "not_applicable", "Greenhouse climate and irrigation are excluded from open field")
        elif environment_status == "completed":
            # The v1 greenhouse cycle uses the legacy shared buffer. Do not
            # claim scoped isolation merely because scoped ingest v2 exists.
            issue("legacy_climate_buffer", "This climate inference uses the existing unscoped v1 readings buffer")
            cycle_decisions = _object(environment.get("decisions"))
            cycle_results = _object(cycle_decisions.get("results"))
            add("climate_model", "completed" if isinstance(environment.get("prediction"), dict) else None,
                "Climate model prediction from the existing v1 cycle")
            add("rule3", _object(cycle_results.get("rule3")).get("status"),
                "Environmental review; no direct actuator instruction")
            rule4 = _object(cycle_results.get("rule4"))
            if "rule4_team_irrigation" in result.get("executed_components", []):
                add("rule4", rule4.get("status"), "Independent irrigation rule and threshold safety guards")
                if _normalized(rule4.get("status")) in {"blocked", "insufficient_data"}:
                    issue("irrigation_not_authorized", "Rule 4 did not produce an unblocked supported irrigation assessment")
            else:
                add("rule4", "not_requested", "Irrigation was not requested")
        elif environment_status == "awaiting_six_cadenced_readings":
            for node in ("climate_model", "rule3", "rule4"):
                add(node, "insufficient_data", "Six valid cadenced readings are not available")
            issue("climate_history_missing", "Greenhouse climate evaluation requires six valid readings")
        else:
            for node in ("climate_model", "rule3", "rule4"):
                add(node, "not_requested", "Greenhouse climate cycle has not been requested")
        disease = _object(result.get("disease_monitoring"))
        if disease.get("status") == "awaiting_leaf_image":
            add("disease_model", "not_requested", "Leaf image is optional and was not supplied")
            add("rule5", "not_requested", "No disease prediction is available")
        else:
            pred = _object(disease.get("prediction"))
            rule5 = _object(disease.get("rule_5"))
            add("disease_model", pred.get("status"), "Existing crop-specific image classifier output")
            add("rule5", rule5.get("status"), "Disease guidance inherits confidence and safety gates")
            if _normalized(rule5.get("status")) in {"insufficient_data", "blocked"}:
                issue("disease_guidance_limited", "Disease guidance is unavailable or limited for this inference")
        advisory = _object(result.get("disease_environment_advisory"))
        if advisory.get("advisory_review_only") or advisory.get("status") == "advisory_review_only":
            issue("disease_environment_review_requested", "Disease advice requests an independent environmental review; no irrigation or actuator request")

    safety = _object(result.get("safety"))
    unexpected_physical = any(safety.get(k) is True for k in
        ("actuator_execution_performed", "pump_command_sent", "automatic_treatment", "hardware_connected"))
    if unexpected_physical:
        issue("unexpected_physical_activity", "Workflow reports physical execution; this is outside the permitted system scope")
    # 'conflicts' stays empty until rule-specific, evidence-supported conflict
    # policies exist; warnings/limitations must not be mislabeled as conflicts.
    active_states = [c["status"] for c in components if c["status"] != "skipped"]
    if unexpected_physical or "blocked" in active_states:
        overall = "blocked"
    elif "failed" in active_states:
        overall = "completed_with_limits"
    elif "insufficient_data" in active_states or issues:
        overall = "completed_with_limits"
    else:
        overall = "completed"
    return {
        "schema_version": "1.0",
        "engine": "gate04_m04_read_only_fusion",
        "scenario_id": result.get("scenario_id"),
        "summary_status": overall,
        "component_trace": components,
        "issues": issues,
        "conflicts": [],
        "conflict_detection_status": "not_implemented_in_m04",
        "safety": {"recommendation_only": not unexpected_physical,
                   "physical_execution_reported": unexpected_physical,
                   "physical_command_authorized_by_engine": False},
        "weather_aware_ranking_implemented": False,
        "scoped_climate_inference_implemented": False,
        "decision_persisted": False,
        "automatic_actuation": False,
    }


def with_decision_summary(result: dict[str, Any]) -> dict[str, Any]:
    result["decision_summary"] = build_decision_summary(result)
    # M08: an additive, explicit opt-in READ-ONLY policy preview. The accepted
    # M04 decision_summary and original v1 contract remain bit-for-bit intact
    # when this flag is absent (the production/default behavior).
    import os
    if os.environ.get("AGRISENSE_ENABLE_M08_DECISION_PREVIEW") == "1":
        from services.decision_policy_m08 import reconcile_workflow_v1
        result["decision_bundle_m08_preview"] = reconcile_workflow_v1(
            result, result["decision_summary"]
        )
    return result
