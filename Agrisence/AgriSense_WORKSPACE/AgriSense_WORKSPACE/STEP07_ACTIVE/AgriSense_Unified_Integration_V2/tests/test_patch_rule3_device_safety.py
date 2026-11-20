"""Permanent no-hardware regression tests for Rule 3's device safety gate."""
from datetime import datetime, timedelta, timezone

import pytest

from controllers.base import VentilationController
from rules.rule3_dynamic import _build_action


def devices(now, *, readable=True, healthy=True, state="closed", changed_at="old"):
    timestamp = (
        (now - timedelta(minutes=10)).isoformat() if changed_at == "old"
        else (now - timedelta(seconds=20)).isoformat() if changed_at == "recent"
        else changed_at
    )
    return {"vent": {"readable": readable, "healthy": healthy, "state": state,
                     "last_changed_at": timestamp}}


@pytest.mark.parametrize("case,opts,settings,blocked", [
    ("default disabled", {}, {}, "automatic_control_disabled"),
    ("unhealthy", {"healthy": False}, {"control_enabled": True}, "device_not_readable_and_healthy"),
    ("not readable", {"readable": False}, {"control_enabled": True}, "device_not_readable_and_healthy"),
    ("unknown state", {"state": "unknown"}, {"control_enabled": True}, "current_device_state_unknown"),
    ("missing state timestamp", {"changed_at": None}, {"control_enabled": True}, "last_changed_at_missing"),
    ("rapid switching", {"changed_at": "recent"}, {"control_enabled": True}, "minimum_state_change_interval"),
    ("invalid timing setting", {}, {"control_enabled": True, "min_state_change_s": -5}, "invalid_min_state_change_s"),
])
def test_unsafe_device_action_is_never_executable(case, opts, settings, blocked):
    now = datetime.now(timezone.utc)
    action = _build_action("vent", "open", case, devices(now, **opts), settings, now)
    assert action["executable"] is False, case
    assert blocked in action["blocked_by"], case


def test_even_eligible_rule3_action_remains_recommendation_only():
    now = datetime.now(timezone.utc)
    action = _build_action("vent", "open", "cooling", devices(now),
                           {"control_enabled": True, "min_state_change_s": 300}, now)
    assert action["executable"] is True  # Rule 3 eligibility is NOT hardware authorization.
    result = VentilationController().evaluate({"commands": [action]})
    assert result["mode"] == "recommendation_only"
    assert result["command"] is None
    assert result["executed"] is False
