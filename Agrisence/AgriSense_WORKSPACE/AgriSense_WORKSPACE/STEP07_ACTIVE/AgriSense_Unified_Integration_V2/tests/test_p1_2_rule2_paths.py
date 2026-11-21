"""P1-2: the legacy builtin Rule 2 must stay separate from the trusted scoring path.

Pinned assertions:
  - the registry's ACTIVE rule2 is the comprehensive plugin (not the legacy builtin)
  - every production caller goes through the registry indirection
  - the legacy builtin is registry-compat legacy: it has no weather criterion and
    reports no weather provenance, so it can never masquerade as the trusted path
  - the legacy builtin cannot be silently swapped for the active path
"""
import inspect
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from services.core_component_registry import (
    invoke, selected, REGISTRY_PATH, read_registry,
)


def test_registry_active_rule2_is_comprehensive_plugin():
    registry = read_registry()
    assert registry["active"]["rule2"] == "rule2_comprehensive_v3"
    key, entry = selected("rule2")
    assert key == "rule2_comprehensive_v3"
    assert entry["type"] == "reviewed_rule_plugin_v1"
    assert entry["artifact"].startswith("components/team_rule2/")
    assert entry.get("trusted_code_reviewed") is True


def test_registry_has_no_active_legacy_builtin_fallback():
    registry = read_registry()
    assert registry["active"]["rule2"] != "team_v1_2_4"
    legacy = registry["components"]["rule2"]["team_v1_2_4"]
    assert legacy["type"] == "team_builtin_v1"  # registered, but NOT active


def test_registry_sha_verification_passes_for_active_plugin():
    # No exception means the reviewed plugin is SHA-verified.
    key, _entry = selected("rule2")
    assert key == "rule2_comprehensive_v3"


def test_legacy_builtin_signature_rejects_weather_kwarg():
    # The legacy builtin cannot be silently substituted for the active plugin:
    # the plugin accepts weather=...; the legacy builtin has no such parameter.
    from rules.rule2_crop_suitability import evaluate_crops as legacy_eval
    sig = inspect.signature(legacy_eval)
    assert "weather" not in sig.parameters
    with pytest.raises(TypeError):
        legacy_eval({}, environment="open_field", soil_result={}, weather={"air_temperature_c": 30})


def _load_profiles():
    from rules.backend_adapter import _load_profile_data
    from config.settings import BASE_DIR
    return _load_profile_data(Path(BASE_DIR) / "config" / "profiles_dynamic_draft.json")


def test_active_invoked_path_reports_weather_provenance_and_weather_scored():
    """The trusted path returns weather-scored crop evidence; the legacy builtin does not."""
    from services.weather_provider import resolve_weather
    from rules.rule1_soil_analysis import analyze_soil
    import services.core_component_registry as registry_service

    profile_data = _load_profiles()
    soil_result = analyze_soil({"measurements": {"ph": 6.2, "ec": 1200}, "timestamp": datetime.now(timezone.utc).isoformat()}, now=datetime.now(timezone.utc))
    # A fresh, verified weather reading, resolved through the same resolver the
    # app uses, so the active path is exercised with realistic evidence.
    weather = resolve_weather(
        {"air_temperature_c": 30.0,
         "timestamp": datetime.now(timezone.utc).isoformat()},
        farm=None, plot=None,
    )
    output = invoke("rule2", profile_data, environment="open_field",
                    soil_result=soil_result, target_crop="tomato", weather=weather)
    assert output.get("weather_scored") is True
    assert isinstance(output.get("weather_provenance"), dict)
    assert output["weather_provenance"].get("unit_verified") is not None


def test_legacy_builtin_is_not_the_registered_production_behavior():
    """The legacy builtin cannot satisfy the comprehensive active contract:
    it reports no weather_scored flag and no weather provenance key at all."""
    from rules.rule2_crop_suitability import evaluate_crops as legacy_eval
    from rules.rule1_soil_analysis import analyze_soil

    profile_data = _load_profiles()
    soil_result = analyze_soil({"measurements": {"ph": 6.2, "ec": 1200}, "timestamp": datetime.now(timezone.utc).isoformat()}, now=datetime.now(timezone.utc))
    output = legacy_eval(profile_data, environment="open_field", soil_result=soil_result, target_crop="tomato")
    assert "weather_scored" not in output
    assert "weather_provenance" not in output
    assert output.get("rule") == "rule2_crop_suitability"


def test_production_callers_go_through_the_registry_not_the_legacy_builtin():
    """No production (non-test, non-registry) module imports the legacy builtin
    directly; the single allowed indirection is the registry's BUILTIN map."""
    import services.preplanting_service
    import api.unified_workflow

    preplanting_src = Path("services/preplanting_service.py").read_text(encoding="utf-8")
    workflow_src = Path("api/unified_workflow.py").read_text(encoding="utf-8")
    for label, src in (("services/preplanting_service.py", preplanting_src),
                       ("api/unified_workflow.py", workflow_src)):
        assert "rules.rule2_crop_suitability" not in src, label
        assert "rules/rule2_crop_suitability" not in src, label

    # The registry's own BUILTIN map is the only legitimate path to the legacy
    # builtin.
    import services.core_component_registry as registry_module
    assert "rules/rule2_crop_suitability.py" in str(registry_module.BUILTIN.get("rule2"))


def test_comprehensive_plugin_module_is_the_active_implementation():
    """The ACTIVE plugin entry point dispatches to the comprehensive engine."""
    key, entry = selected("rule2")
    plugin_path = Path(entry["artifact"])
    assert key == "rule2_comprehensive_v3"
    src = plugin_path.read_text(encoding="utf-8")
    assert "rules.rule2_comprehensive" in src
    assert "rule2_crop_suitability" not in src
