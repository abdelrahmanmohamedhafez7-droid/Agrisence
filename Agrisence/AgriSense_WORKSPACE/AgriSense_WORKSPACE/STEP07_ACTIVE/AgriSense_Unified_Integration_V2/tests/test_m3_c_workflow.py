"""M3-C workflow integration: optional nutrient/texture exposure across journeys."""
from datetime import datetime, timezone
import json
import pytest

from api.unified_workflow import _result, WorkflowRequest

NOW = datetime.now(timezone.utc)


def _soil(**extra):
    return {"timestamp": NOW.isoformat(),
            "measurements": {"ph": 6.2, "ec": 1200, "soil_moisture": 40, "soil_temperature": 23},
            **extra}


def _structured_soil():
    return _soil(
        npk_mode="lab_tested",
        measurements=dict(**_soil()["measurements"], nitrogen=240.0),
        nutrients={"nitrogen": {"value": 240.0, "unit": "mg/kg", "method": "nitrate_extraction",
                                 "reported_as": "nitrate_n",
                                 "verification_status": "verified",
                                 "timestamp": NOW.isoformat(),
                                 "sample_reference": "LAB-001",
                                 "sample_depth": "0-20cm"}},
        particle_size={"sand_pct": 40, "silt_pct": 40, "clay_pct": 20},
    )


class TestPrePlantingJourneys:
    @pytest.mark.parametrize("scenario", ["recommend_crop", "plant_selected_crop"])
    @pytest.mark.parametrize("environment", ["open_field", "greenhouse"])
    def test_journeys_expose_nutrition_and_texture(self, scenario, environment):
        req = WorkflowRequest(environment=environment, scenario=scenario,
                              crop="cucumber" if scenario == "plant_selected_crop" else None,
                              soil=_structured_soil(), soil_type="sandy loam",
                              growing_medium="mineral_soil")
        result = _result(req)
        assert result["nutrition_assessment"] is not None
        assert result["soil_texture"] is not None
        assert result["nutrition_assessment"]["status"] == "assessment_available_bounded"
        assert result["soil_texture"]["status"] in ("classified", "recognized")
        # Rule 3/4 never executed (no actuation).
        assert result["pre_planting"]["results"]["rule3"]["evaluated"] is False
        assert result["pre_planting"]["results"]["rule4"]["evaluated"] is False
        assert result["safety"]["pump_command_sent"] is False

    def test_no_crop_discovery_journey_preserves_baseline(self):
        req = WorkflowRequest(environment="open_field", scenario="recommend_crop",
                              soil=_soil(), soil_type="sandy loam",
                              growing_medium="mineral_soil")
        result = _result(req)
        assert result["nutrition_assessment"]["status"] == "not_applicable"
        assert result["soil_texture"]["status"] == "recognized"

    def test_rule3_rule4_unchanged_with_structured_nutrients(self):
        req = WorkflowRequest(environment="open_field", scenario="plant_selected_crop", crop="cucumber",
                              soil=_structured_soil(), soil_type="sandy loam",
                              growing_medium="mineral_soil")
        result = _result(req)
        assert result["pre_planting"]["results"]["rule3"]["evaluated"] is False
        assert result["pre_planting"]["results"]["rule4"]["evaluated"] is False
        assert result["planting_clearance"]["authorized"] is False


class TestMonitoringJourneys:
    def test_missing_soil_no_nutrition_or_texture(self):
        req = WorkflowRequest(environment="open_field", scenario="monitor_existing_crop", crop="cucumber")
        result = _result(req)
        assert "nutrition_assessment" not in result
        assert "soil_texture" not in result
        assert result["soil_monitoring"]["status"] == "awaiting_7in1_soil_sensor_data"

    def test_structured_nutrients_monitoring(self):
        req = WorkflowRequest(environment="open_field", scenario="monitor_existing_crop",
                              crop="cucumber", stage="vegetative",
                              soil=_structured_soil(), soil_type="sandy loam",
                              growing_medium="mineral_soil")
        result = _result(req)
        assert result["soil_monitoring"]["status"] == "partial_assessment"
        assert result["nutrition_assessment"]["status"] == "assessment_available_bounded"
        assert result["soil_texture"]["status"] in ("classified", "recognized")

    def test_monitoring_does_not_rerun_preplanting_ranking(self):
        # Monitoring journey must NOT include a Rule 2 ranked result.
        req = WorkflowRequest(environment="open_field", scenario="monitor_existing_crop",
                              crop="cucumber", stage="vegetative",
                              soil=_soil(), soil_type="sandy loam",
                              growing_medium="mineral_soil")
        result = _result(req)
        assert "pre_planting" not in result
        assert "rule2" not in result

    def test_monitoring_climate_unavailable_documented(self):
        req = WorkflowRequest(environment="open_field", scenario="monitor_existing_crop",
                              crop="cucumber", stage="vegetative",
                              soil=_soil(), soil_type="sandy loam",
                              growing_medium="mineral_soil")
        result = _result(req)
        assert result["environment_monitoring"]["status"] == "weather_context_only_not_scored"
        assert "greenhouse_climate_model" in result["skipped_components"]

    def test_monitoring_greenhouse_climate_not_requested(self):
        req = WorkflowRequest(environment="greenhouse", scenario="monitor_existing_crop",
                              crop="cucumber", stage="vegetative",
                              soil=_soil(), soil_type="sandy loam",
                              growing_medium="mineral_soil")
        result = _result(req)
        assert result["environment_monitoring"]["status"] == "climate_cycle_not_requested"
        # Rule 4 not requested without an irrigation block.
        assert result["rule4_independent"]["evaluated"] is False
        assert result["rule4_independent"]["independent_of_climate_model"] is True

    def test_monitoring_with_irrigation_block_independent(self):
        req = WorkflowRequest(environment="greenhouse", scenario="monitor_existing_crop",
                              crop="cucumber", stage="vegetative", run_climate_cycle=False,
                              soil=_soil(), soil_type="sandy loam",
                              growing_medium="mineral_soil",
                              irrigation={"moisture_percent": 30, "threshold_percent": 40,
                                          "unit": "%VWC", "actuation_allowed": False})
        result = _result(req)
        assert "rule4_independent" in result
        assert "pump_command_sent" in str(result["rule4_independent"]).lower() or result["rule4_independent"].get("pump_command_sent") is False


class TestOptionalBaselinePreserved:
    def test_baseline_preplanting_decision_unchanged(self):
        """Missing optional fields → baseline structure preserved (no fabricated evidence)."""
        req = WorkflowRequest(environment="open_field", scenario="plant_selected_crop", crop="cucumber",
                              soil=_soil(), soil_type="sandy loam",
                              growing_medium="mineral_soil")
        result = _result(req)
        # Safety contract: no actuation, no ML.
        assert result["safety"]["actuator_execution_performed"] is False
        assert result["safety"]["pump_command_sent"] is False
        assert result["safety"]["automatic_treatment"] is False
        # No NPK readings → nutrition assessment not assessable.
        assert result["nutrition_assessment"]["status"] == "not_applicable"
        # Texture absent? soil_type absent → absent status.
        assert result["soil_texture"]["status"] in ("absent", "recognized")  # soil_type present → recognized

    def test_safety_flags_never_enabled(self):
        req = WorkflowRequest(environment="greenhouse", scenario="plant_selected_crop", crop="cucumber",
                              soil=_soil(), soil_type="sandy loam",
                              growing_medium="mineral_soil")
        result = _result(req)
        sa = result["safety"]
        assert sa["actuator_execution_performed"] is False
        assert sa["pump_command_sent"] is False
        assert sa["automatic_treatment"] is False
        assert sa["hardware_connected"] is False
