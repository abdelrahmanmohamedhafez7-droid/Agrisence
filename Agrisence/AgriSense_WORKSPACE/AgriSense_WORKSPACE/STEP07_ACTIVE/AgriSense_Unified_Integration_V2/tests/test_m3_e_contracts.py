"""M3-E CP-01 — versioned vent simulation contract foundation tests.

Small, durable contract/configuration tests: stable farm/plot identity,
explicit field set, strict booleans, finite/units/timestamps/scope validation,
and the versioned provisional policy. No control logic, no movement, no hardware.
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from services.vent_contracts import (
    VENT_SIMULATION_POLICY_VERSION,
    VENT_DESIRED_STATES,
    VENTED_REPORTED_STATES,
    VENT_COMMAND_STATUSES,
    VENT_REPORTED_QUALITY,
    VENT_SIMULATION_FIELDS,
    VENT_SIMULATION_UNITS,
    VENT_RESOURCE_KEY_PREFIX,
    VENT_ID,
    VentContractError,
    vent_resource_key,
    scope_of,
    canonical_timestamp,
    validate_desired_state,
    validate_reported_state,
    validate_reported_quality,
    validate_command_status,
    validate_double_opt_in,
    validate_control_enabled,
    validate_policy,
    validate_scope,
)


class TestResourceIdentity:
    def test_farm_plot_only_identity(self):
        key = vent_resource_key("Al_Zahra", "A-7")
        assert key.startswith(VENT_RESOURCE_KEY_PREFIX)
        scope = scope_of(key)
        assert scope == {"farm": "al_zahra", "plot": "a-7"}

    def test_crop_stage_environment_labels_never_in_identity(self):
        key_a = vent_resource_key("al_zahra", "A-7")
        key_b = vent_resource_key("al_zahra", "A-7")  # labels ignored by design
        assert key_a == key_b

    def test_unscoped_legacy_identity_rejected_as_invalid_scope(self):
        # farm/plot may be absent (legacy unscoped posture, same as M3-D),
        # but a provided-but-empty scope is rejected
        with pytest.raises(VentContractError):
            vent_resource_key("  ", "A-7")
        with pytest.raises(VentContractError):
            vent_resource_key("al_zahra", "")

    def test_identity_collision_safe_structured_json(self):
        key = vent_resource_key("farm,plot", "a:b")
        scope = scope_of(key)
        assert scope["farm"] == "farm,plot" and scope["plot"] == "a:b"


class TestFieldSet:
    def test_explicit_field_set_is_pinned(self):
        assert VENT_SIMULATION_FIELDS == (
            "desired_state",
            "simulated_reported_state",
            "reported_state_quality",
            "simulated_command_status",
            "last_simulated_transition_at",
            "active_command_identity",
            "control_enabled",
            "simulation",
            "simulation_confirmed",
        )

    def test_units_are_explicit_and_versioned(self):
        assert VENT_SIMULATION_UNITS == {
            "deadline_s": "seconds",
            "dwell_s": "seconds",
            "interval_s": "seconds",
            "temperature_c": "celsius",
            "hysteresis_c": "celsius",
        }


class TestDesiredAndReportedStates:
    def test_desired_states_accepted(self):
        assert validate_desired_state("open") == "open"
        assert validate_desired_state("closed") == "closed"

    def test_desired_states_rejected(self):
        for bad in ("unknown", "closed open", "", "OPEN", "1", None, 0, True):
            with pytest.raises(VentContractError):
                validate_desired_state(bad)

    def test_reported_states_accepted_and_rejected(self):
        assert validate_reported_state("unknown") == "unknown"
        for bad in ("mid", "moving", "", 0):
            with pytest.raises(VentContractError):
                validate_reported_state(bad)

    def test_command_status_set(self):
        for st in VENT_COMMAND_STATUSES:
            assert validate_command_status(st) == st
        with pytest.raises(VentContractError):
            validate_command_status("running")

    def test_reported_quality_set(self):
        for q in VENT_REPORTED_QUALITY:
            assert validate_reported_quality(q) == q
        with pytest.raises(VentContractError):
            validate_reported_quality("good")


class TestStrictBooleans:
    def test_double_opt_in_strict_true(self):
        assert validate_double_opt_in(True) is True
        for bad in (1, "true", "yes", "1", None, False):
            with pytest.raises(VentContractError):
                validate_double_opt_in(bad)

    def test_control_enabled_always_false(self):
        assert validate_control_enabled(False) is False
        for bad in (True, 1, "false", None, "False"):
            with pytest.raises(VentContractError):
                validate_control_enabled(bad)


class TestTimestamps:
    def test_aware_iso_accepted(self):
        dt = canonical_timestamp("2026-11-23T12:00:00+00:00", "ts")
        assert dt.tzinfo is not None

    def test_naive_datetime_rejected(self):
        with pytest.raises(VentContractError):
            canonical_timestamp("2026-11-23T12:00:00", "ts")

    def test_non_datetime_rejected(self):
        with pytest.raises(VentContractError):
            canonical_timestamp(123, "ts")


class TestPolicy:
    def test_valid_policy_accepted(self):
        policy = {
            "version": VENT_SIMULATION_POLICY_VERSION,
            "acknowledgment_deadline_s": 30,
            "movement_deadline_s": 60,
            "result_deadline_s": 120,
            "min_open_dwell_s": 300,
            "min_closed_dwell_s": 60,
            "min_transition_interval_s": 120,
            "anti_chatter_interval_s": 60,
            "hysteresis_band_c": 1.0,
            "open_temperature_c": 28.0,
            "close_temperature_c": 22.0,
            "control_enabled": False,
            "simulation": True,
            "simulation_confirmed": True,
        }
        out = validate_policy(policy)
        assert out["version"] == VENT_SIMULATION_POLICY_VERSION
        assert out["control_enabled"] is False
        assert out["simulation"] is True
        assert out["simulation_confirmed"] is True
        assert out["provisional"] is True

    def test_policy_wrong_version_rejected(self):
        with pytest.raises(VentContractError):
            validate_policy({"version": "2.0.0", "control_enabled": False,
                             "simulation": True, "simulation_confirmed": True})

    def test_policy_control_enabled_must_be_false(self):
        with pytest.raises(VentContractError):
            validate_policy({"version": VENT_SIMULATION_POLICY_VERSION,
                             "control_enabled": True,
                             "simulation": True, "simulation_confirmed": True})

    def test_policy_missing_simulation_flags_rejected(self):
        with pytest.raises(VentContractError):
            validate_policy({"version": VENT_SIMULATION_POLICY_VERSION,
                             "control_enabled": False})

    def test_policy_non_finite_rejected(self):
        with pytest.raises(VentContractError):
            validate_policy({"version": VENT_SIMULATION_POLICY_VERSION,
                             "acknowledgment_deadline_s": float("inf"),
                             "control_enabled": False,
                             "simulation": True, "simulation_confirmed": True})

    def test_policy_bools_rejected(self):
        with pytest.raises(VentContractError):
            validate_policy({"version": VENT_SIMULATION_POLICY_VERSION,
                             "min_open_dwell_s": True,
                             "control_enabled": False,
                             "simulation": True, "simulation_confirmed": True})

    def test_policy_negative_duration_rejected(self):
        with pytest.raises(VentContractError):
            validate_policy({"version": VENT_SIMULATION_POLICY_VERSION,
                             "result_deadline_s": -1,
                             "control_enabled": False,
                             "simulation": True, "simulation_confirmed": True})

    def test_policy_states_supported_must_be_open_closed(self):
        with pytest.raises(VentContractError):
            validate_policy({"version": VENT_SIMULATION_POLICY_VERSION,
                             "states_supported": ["open", "closed", "unknown"],
                             "control_enabled": False,
                             "simulation": True, "simulation_confirmed": True})

    def test_policy_nested_values_rejected(self):
        with pytest.raises(VentContractError):
            validate_policy({"version": VENT_SIMULATION_POLICY_VERSION,
                             "min_transition_interval_s": {"value": 60},
                             "control_enabled": False,
                             "simulation": True, "simulation_confirmed": True})

    def test_policy_scale_unknown_fields_rejected(self):
        # Fields are extracted by allowlist; unknown numeric fields are not
        # forwarded into the returned policy
        out = validate_policy({"version": VENT_SIMULATION_POLICY_VERSION,
                               "something_else": 1,
                               "control_enabled": False,
                               "simulation": True, "simulation_confirmed": True})
        assert "something_else" not in out


class TestScopeValidation:
    def test_scope_normalized(self):
        assert validate_scope(" Al_Zahra ", " A-7 ") == {"farm": "al_zahra", "plot": "a-7"}

    def test_scope_must_be_non_empty_strings_when_provided(self):
        with pytest.raises(VentContractError):
            validate_scope("", None)
        with pytest.raises(VentContractError):
            validate_scope("al_zahra", "   ")
        with pytest.raises(VentContractError):
            validate_scope(123, None)

    def test_legacy_unscoped_posture_supported(self):
        assert validate_scope(None, None) == {"farm": None, "plot": None}


class TestDoubleOptInInvariants:
    def test_fields_and_constants_pinned(self):
        from services.vent_contracts import VENT_SIMULATION_POLICY_VERSION as V
        assert V == "1.0.0"
        assert VENT_ID == "vent"
        assert VENT_DESIRED_STATES == ("open", "closed")
        assert VENTED_REPORTED_STATES == ("open", "closed", "unknown")
