"""The six V4 journeys, driven through the product's own entry points (GC-G06-S01 CP03).

The rule this module follows: a journey is a **request a real client sends to a real route**, and what
it asserts is what the product *did*, never what a test wished it would do. Concretely:

* every request goes over HTTP through the authenticated client, so the identity, scope and permission
  boundary is the real one;
* a branch that cannot run on this host (the disease model, the climate model) is recorded as
  **environment-blocked** -- never as a pass, and never papered over with a fabricated sensor value;
* nothing here writes to a rule, a threshold or a preprocessing step: the payloads carry evidence, and
  the normalisation that happens is the product's own boundary normalisation.

The observation record is deliberately flat and machine-readable so the evidence documents can be
generated from an actual run instead of from prose.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

FARM = "al_zahra"
PLOT = "A-7"

#: The six journeys of V4, in the order the plan names them.
JOURNEYS = (
    {"id": "J1", "label": "open-field selected crop",
     "environment": "open_field", "scenario": "plant_selected_crop", "crop": "tomato"},
    {"id": "J2", "label": "open-field recommendation",
     "environment": "open_field", "scenario": "recommend_crop", "crop": None},
    {"id": "J3", "label": "open-field existing crop (soil, nutrition, irrigation, disease)",
     "environment": "open_field", "scenario": "monitor_existing_crop", "crop": "cucumber"},
    {"id": "J4", "label": "greenhouse selected crop",
     "environment": "greenhouse", "scenario": "plant_selected_crop", "crop": "tomato"},
    {"id": "J5", "label": "greenhouse recommendation",
     "environment": "greenhouse", "scenario": "recommend_crop", "crop": None},
    {"id": "J6", "label": "greenhouse existing crop (climate/R3, both windows, R4, camera/R5)",
     "environment": "greenhouse", "scenario": "monitor_existing_crop", "crop": "tomato"},
)


def _iso(moment: datetime) -> str:
    return moment.replace(microsecond=0).isoformat()


def _soil(now: datetime, *, farm: str = FARM, plot: str = PLOT) -> dict:
    """A complete 7-in-1 reading with the provenance the boundary requires. Never invented twice."""
    return {"timestamp": _iso(now - timedelta(seconds=5)),
            "source": "simulation", "farm": farm, "plot": plot,
            "measurements": {"ph": 6.2, "ec": 1200, "soil_moisture": 42.0,
                             "soil_temperature": 22.5},
            "npk_mode": "device_reported_unverified"}


def _weather(now: datetime) -> dict:
    return {"air_temperature_c": 24.0, "humidity_pct": 55.0, "wind_speed_ms": 2.4,
            "rainfall_mm": 0.0, "solar_radiation_wm2": 540.0, "timestamp": _iso(now)}


def _greenhouse_observations() -> dict:
    return {"stage": "vegetative", "period": "day", "air_temperature": 27.5,
            "air_humidity": 71.0, "co2_ppm": 720.0, "dli_mol": 17.0}


def _tank(now: datetime, value: float = 80.0) -> dict:
    return {"type": "tank",
            "tank": {"level_pct": {"value": value, "unit": "%",
                                   "timestamp": _iso(now - timedelta(seconds=2)),
                                   "quality": "ok"}}}


def irrigation_block(now: datetime, *, medium: str = "peat_perlite",
                     value: float = 30.0) -> dict:
    """A software-only irrigation block: explicitly simulated, explicitly confirmed, no pump.

    The pump is not commanded anywhere in this candidate; the decision is reported as a
    recommendation and the response's safety block says so.
    """
    return {"medium": medium, "moisture_method": "capacitive_calibrated",
            "simulation": True, "simulation_confirmed": True,
            "moisture": {"value": value, "unit": "%VWC", "method": "capacitive_calibrated",
                         "timestamp": _iso(now - timedelta(seconds=2)), "quality": "ok"},
            "water_source": _tank(now),
            "dose": {"dose_ml": 150, "wait_s": 300, "max_cycle_ml": 300,
                     "max_daily_ml": 300, "max_run_s": 600, "flow_ml_per_min": 105}}


def payload(journey_id: str, *, now: datetime | None = None, farm: str = FARM,
            plot: str = PLOT) -> dict:
    """The request body for one journey, built at request time (never a stale fixture)."""
    now = now or datetime.now(timezone.utc)
    journey = next(item for item in JOURNEYS if item["id"] == journey_id)
    body: dict = {"environment": journey["environment"], "scenario": journey["scenario"],
                  "crop": journey["crop"], "farm": farm, "plot": plot,
                  "growing_medium": "mineral_soil", "soil_type": "sandy loam",
                  "soil": _soil(now, farm=farm, plot=plot),
                  "measurement_methods": {"ph": "soil_water_1:2", "ec": "saturated_paste"}}
    if journey["environment"] == "open_field":
        body["weather"] = _weather(now)
        if journey["scenario"] == "monitor_existing_crop":
            body["stage"] = "vegetative"
            body["irrigation"] = irrigation_block(now, medium="mineral_soil", value=20.0)
    else:
        body["greenhouse_observations"] = _greenhouse_observations()
        if journey["scenario"] == "monitor_existing_crop":
            body["stage"] = "vegetative"
            body["irrigation"] = irrigation_block(now)
    return body


def six_readings(now: datetime, *, farm: str = FARM, plot: str = PLOT) -> list[dict]:
    """Six cadenced readings, five minutes apart -- the only thing that can open the climate cycle."""
    readings = []
    for index in range(6):
        moment = now - timedelta(minutes=5 * (5 - index))
        readings.append({"farm": farm, "plot": plot, "timestamp": _iso(moment),
                         "air_temperature": 26.0 + 0.2 * index,
                         "air_humidity": 68.0 + 0.5 * index,
                         "co2_ppm": 700.0 + 5.0 * index,
                         "solar_radiation_wm2": 420.0 + 10.0 * index})
    return readings


# --------------------------------------------------------------------------- #
# observation
# --------------------------------------------------------------------------- #
def observe(journey_id: str, response) -> dict:
    """What the product actually did, in a shape the evidence can quote.

    Every field is read defensively: an absent branch is reported as absent, not as false success.
    """
    body = response.json() if response.status_code < 500 else {}
    status = response.status_code
    executed = list(body.get("executed_components") or [])
    skipped = list(body.get("skipped_components") or [])
    safety = body.get("safety") or {}
    climate = body.get("environment_monitoring") or {}
    rule4 = body.get("rule4_independent") or {}
    disease = body.get("disease_monitoring") or {}
    record = {
        "journey": journey_id,
        "http_status": status,
        "scenario_id": body.get("scenario_id"),
        "environment": body.get("environment"),
        "scenario": body.get("scenario"),
        "status_field": body.get("status"),
        "scope": body.get("scope"),
        "executed_components": executed,
        "skipped_components": skipped,
        "rule1_routing": body.get("rule1_routing"),
        "rule1_executed": any(item.endswith("soil_analysis") or item == "rule1_team_soil_analysis"
                              for item in executed),
        "rule2_executed": any("rule2" in item for item in executed),
        "rule2_ranked_results": bool(body.get("actual_crop_recommendations")
                                    or body.get("combined_advisory_ranking")),
        "rule2_absent_on_monitoring": ("pre_planting" not in body),
        "climate": {"status": climate.get("status"),
                    "prediction_performed": climate.get("prediction_performed"),
                    "executed": any("climate" in item for item in executed)},
        "rule4": {"evaluated": rule4.get("evaluated"),
                  "status": rule4.get("status") or (rule4.get("details") or {}).get("decision"),
                  "pump_command_sent": rule4.get("pump_command_sent", safety.get("pump_command_sent")),
                  "independent_of_climate_model": rule4.get("independent_of_climate_model")},
        "disease": {"status": disease.get("status")},
        "safety": {"actuator_execution_performed": safety.get("actuator_execution_performed"),
                   "pump_command_sent": safety.get("pump_command_sent"),
                   "automatic_treatment": safety.get("automatic_treatment"),
                   "hardware_connected": safety.get("hardware_connected")},
        "declared_execution_plan": body.get("declared_execution_plan"),
        "workflow_version": body.get("workflow_version"),
    }
    record["environment_blocked"] = [
        name for name, blocked in (
            ("climate_model", climate.get("status") in {"climate_cycle_unavailable",
                                                        "awaiting_six_cadenced_readings"}),
            ("disease_model", disease.get("status") == "awaiting_leaf_image"),
        ) if blocked]
    return record


def summary(records: list[dict]) -> dict:
    """Machine-derived counts, split by evidence class. Nothing here is a verdict."""
    def _count(predicate) -> int:
        return sum(1 for record in records if predicate(record))

    return {
        "journeys": len(records),
        "http_200": _count(lambda r: r["http_status"] == 200),
        "rule1_dispatched_through_registry": _count(
            lambda r: (r["rule1_routing"] or {}).get("route") ==
            "services.core_component_registry.invoke"),
        "rule2_executed": _count(lambda r: r["rule2_executed"]),
        "rule4_evaluated": _count(lambda r: bool(r["rule4"]["evaluated"])),
        "climate_executed": _count(lambda r: bool(r["climate"]["executed"])),
        "physical_actuation_claimed": _count(
            lambda r: bool(r["safety"]["actuator_execution_performed"])
            or bool(r["safety"]["pump_command_sent"])),
        "environment_blocked_branches": _count(lambda r: bool(r["environment_blocked"])),
        "executed": len(records),
        "synthetic_scope": _count(lambda r: True),
        "real_model_inference": 0,
        "real_notification_delivery": 0,
    }
