"""Pytest adapters for the original scenario scripts (kept for CLI use too)."""
import importlib
import pytest


@pytest.mark.parametrize(
    ("module_name", "expected"),
    [
        ("test_common", ["ALL COMMON TESTS PASSED"]),
        ("test_flow_integration", ["Exact flow => irrigate_recommended", "Low flow => flow_fault", "High flow => flow_fault", "Missing flow => flow_fault"]),
        ("test_invalid_irrigation_readings", ["blocked_sensor", "Wrong method", "Missing timestamp"]),
        ("test_irrigation_conflicts", ["Result: PASS", "blocked_tank", "no_action"]),
        ("test_max_runtime", ["Estimated runtime: 120.0", "Very short maximum runtime", "Pump on: False"]),
        ("test_moisture_response", ["irrigate_recommended", "flow_fault", "Moisture did not increase plausibly"]),
        ("test_moisture_timestamp_cases", ["Same time as dose", "blocked_sensor", "After dose", "irrigate_recommended"]),
        ("test_pre_dose_moisture", ["blocked_sensor", "must be newer than the previous irrigation dose"]),
        ("test_tank_safety", ["Tank 80% => irrigate_recommended", "Tank 3% => blocked_tank", "Missing tank => blocked_tank", "Unknown tank unit => blocked_tank"]),
    ],
)
def test_existing_rule_scenario_script(module_name, expected, capsys):
    module = importlib.import_module(module_name)
    runner = getattr(module, "run_tests", None) or getattr(module, "main")
    runner()
    output = capsys.readouterr().out
    assert output.strip(), f"{module_name} produced no scenario output"
    assert "FAIL" not in output, output
    for phrase in expected:
        assert phrase in output, f"{module_name}: missing expected result {phrase!r}\n{output}"
