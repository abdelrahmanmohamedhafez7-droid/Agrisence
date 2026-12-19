"""CP00 -- the inventory must name real entry points and must not introduce duplicate authority."""
from __future__ import annotations

from services.g05 import constants
from services.g05.inventory import cp00_inventory


def test_every_capability_entry_point_resolves():
    data = cp00_inventory()
    assert data["capability_count"] == len(data["capabilities"]) == 22
    unresolved = [(entry["capability"], point["entry_point"])
                  for entry in data["capabilities"]
                  for point in entry["entry_points"] if not point.get("resolved")]
    assert unresolved == []


def test_the_campaign_reuses_the_accepted_components():
    data = cp00_inventory()
    assert data["duplication_guard"]["clean"] is True
    assert data["duplication_guard"]["findings"] == []


def test_all_twelve_requirements_are_owned():
    data = cp00_inventory()
    assert sorted(data["mod_coverage"]) == sorted(f"MOD-{index:02d}" for index in range(1, 13))
    assert all(data["mod_coverage"].values())


def test_the_direct_rule_call_bypass_is_reported_rather_than_hidden():
    """GC-G06-S01 CP01 closed the rule-execution bypass; the auxiliaries stay explicit.

    The inventory is computed from the API module's own import table, so it still *sees* the two
    pinned reviewed helper modules that Rule 1's auxiliary analyses come from. What changed is that
    Rule 1 itself is now dispatched through the accepted registry, and the workflow response carries
    ``rule1_routing`` / ``rule1_auxiliary`` so the resolution is visible to the caller.
    """
    data = cp00_inventory()
    bypass = data["rule_consumer_paths"]
    assert "rule1" in bypass["rules_invoked_through_registry"]
    assert "rules.rule1_soil_analysis" not in " ".join(bypass["rule_modules_imported_directly"])
    assert all("nutrition_assessment" in name or "soil_texture" in name or "rules.common" in name
               for name in bypass["rule_modules_imported_directly"])


def test_flags_record_g05_as_unaccepted():
    assert constants.FLAGS["G05_ACCEPTED"] == "FALSE_PENDING_CENTRAL_REVIEW"
    assert constants.FLAGS["PHYSICAL_ENABLEMENT"] is False
    assert constants.FLAGS["G06_STARTED"] is False
