"""CP04B-1 shared, read-only hazard decision matrix for vent simulation.

This is a conservative consumer of the existing Rule 3/controller assessment,
not a new climate model or a hardware safety policy. It does not create,
execute, or integrate operations. Its movement result is a simulation-only
proposal, not permission to operate hardware or proof of a completed movement.
Callers must supply the service's authoritative reported-state projection, not
an untrusted client claim. The controller retains all existing validation,
timing, evidence and weather contracts; this matrix only narrows its proposals.
"""
from __future__ import annotations


def evaluate_vent_hazards(*, crop, stage, local_dt, air_t, air_rh,
                          outside_t=None, outside_rh=None, weather_safety=None,
                          reported_state=None, farm=None, plot=None, window=None,
                          reference_now=None):
    """Assess protective requirements against the actual frozen Rule 3.

    The preferred position is advisory and conditional on validated climate
    opportunities, not a universally safe direction. Movement is proposed only
    when the controller already proposes that same direction, its hard-safety
    verdict and trusted position allow it, all indoor/outdoor evidence needed
    by this conservative matrix is valid, and no protective requirements
    conflict. Missing outdoor measurements therefore block movement even
    when the controller's pre-matrix policy proposes closing.
    """
    # Import locally: the controller consumes the pure matrix below, while
    # this convenience wrapper performs exactly one controller evaluation.
    from services.vent_controller import evaluate_vent_decision
    decision = evaluate_vent_decision(
        crop=crop, stage=stage, local_dt=local_dt, air_t=air_t, air_rh=air_rh,
        outside_t=outside_t, outside_rh=outside_rh,
        weather_safety=weather_safety, reported_state=reported_state,
        farm=farm, plot=plot, window=window, reference_now=reference_now,
    )
    result = dict(decision["hazard_assessment"])
    result["controller_assessment"] = decision
    return result


def assess_controller_hazards(decision):
    """Classify one already-validated controller result without reevaluation.

    Internal-only: do not feed untrusted caller assertions as assessments.
    The returned gate reasons constrain movement but do not replace the
    controller's independent hard-safety checks or automatic demand policy.
    """
    factors = decision.get("rule3_factors") or {}
    measurements = decision["measurement_safety"]
    indoor, outdoor = measurements["indoor"], measurements["outdoor"]
    weather = measurements["weather_safety"]
    temp_known = indoor.get("temp_ok") is True and factors.get("temp") in ("low", "ok", "high")
    rh_known = indoor.get("rh_ok") is True and factors.get("rh") in ("low", "ok", "high")
    outdoor_known = (outdoor.get("temp_present") is True and outdoor.get("temp_ok") is True
                     and outdoor.get("rh_present") is True and outdoor.get("rh_ok") is True)
    climate_known = temp_known and rh_known
    active = decision.get("active_ventilation_reasons") or []
    heat = temp_known and factors["temp"] == "high"
    cold = temp_known and factors["temp"] == "low"
    humidity = rh_known and factors["rh"] == "high"

    requirements = []
    if heat:
        requirements.append({"hazard": "excessive_heat", "direction": "open",
                             "opportunity_supported": "temperature_cooling" in active})
    if cold:
        requirements.append({"hazard": "excessive_cold", "direction": "closed",
                             "opportunity_supported": True})
    if humidity:
        requirements.append({"hazard": "high_humidity", "direction": "open",
                             "opportunity_supported": "humidity_dehumidification" in active})

    # Cold protection and dehumidification require opposing directions. Even
    # if the existing controller chooses one, this matrix cannot resolve the
    # trade-off without an approved policy; neither movement is authorized.
    conflict = bool(cold and humidity)
    supported = bool(requirements) and all(r["opportunity_supported"] for r in requirements)
    preferred = None
    if climate_known and outdoor_known and supported and not conflict:
        directions = {r["direction"] for r in requirements}
        if len(directions) == 1:
            preferred = next(iter(directions))

    # Weather classification does not treat a stale/invalid adverse label as
    # a verified observation. The controller's final validated reason is set
    # only after provenance, time, quality, scope and diagnostics pass.
    weather_state = "unknown"
    if weather.get("eligible_for_movement") is True:
        weather_state = "clear"
    elif weather.get("reason") == "weather hazard state is 'adverse' — movement blocked":
        weather_state = "adverse"

    position = (decision.get("trusted_current_position")
                if decision.get("position_trusted") is True else None)
    if position not in ("open", "closed"):
        position = None
    reasons = []
    if not climate_known:
        reasons.append("indoor safety evidence or required Rule 3 factor is missing or invalid")
    if not outdoor_known:
        reasons.append("outdoor temperature and humidity evidence must both be valid and fresh")
    if weather_state != "clear":
        reasons.append("weather is adverse or unknown: " + str(weather.get("reason") or "not evaluated"))
    if conflict:
        reasons.append("cold protection and high-humidity ventilation require conflicting positions")
    if requirements and not supported:
        reasons.append("one or more protective opportunities are not supported by the validated assessment")
    if position is None:
        reasons.append("confirmed current reported position is not trusted")
    movement_gate_reasons = list(reasons)
    if decision.get("safety_blocked") is not False:
        reasons.extend(decision.get("safety_reasons") or ["hard-safety verdict is unavailable"])

    proposal = decision.get("proposed_movement")
    target = proposal.get("to") if isinstance(proposal, dict) else None
    authorized = None
    if (not reasons and preferred is not None and target == preferred
            and position != preferred and decision.get("safe_to_move") is True
            and decision.get("status") in ("recommend_open", "recommend_close")):
        authorized = {"from": position, "to": preferred}
        status = "movement_proposed"
    elif reasons:
        status = "blocked"
    elif preferred is not None and position == preferred:
        status = "already_satisfied"
    elif not requirements:
        status = "no_protective_movement"
    else:
        status = "blocked"
        reasons.append("controller did not authorize the preferred protective movement")

    return {
        "status": status,
        "protective_requirements": requirements,
        "conflicting_requirements": conflict,
        "preferred_protective_position": preferred,
        "authorized_movement": authorized,
        "confirmed_reported_position": position,
        "historical_reported_position": decision.get("historical_reported_position"),
        "position_distinction": decision.get("position_distinction"),
        "weather_state": weather_state,
        "reasons": list(dict.fromkeys(reasons)),
        "movement_gate_reasons": list(dict.fromkeys(movement_gate_reasons)),
        "controller_proposed_movement": dict(proposal) if isinstance(proposal, dict) else None,
        "simulation_only": True,
        "control_enabled": False,
        "hardware_actuated": False,
    }
