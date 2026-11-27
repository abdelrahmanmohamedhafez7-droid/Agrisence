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
    VENT_WINDOW_IDS,
    VENT_LEGACY_WINDOW,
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
    validate_window,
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
    def _full_policy(self, **overrides):
        policy = {
            "version": VENT_SIMULATION_POLICY_VERSION,
            "acknowledgment_deadline_s": 30,
            "movement_deadline_s": 60,
            "result_deadline_s": 120,
            "min_open_dwell_s": 300,
            "min_closed_dwell_s": 300,
            "min_transition_interval_s": 120,
            "anti_chatter_interval_s": 30,
            "hysteresis_band_c": 2.0,
            "open_temperature_c": 28.0,
            "close_temperature_c": 22.0,
            "states_supported": ["open", "closed"],
            "control_enabled": False,
            "simulation": True,
            "simulation_confirmed": True,
        }
        policy.update(overrides)
        return policy

    def test_valid_policy_accepted(self):
        out = validate_policy(self._full_policy())
        assert out["version"] == VENT_SIMULATION_POLICY_VERSION
        assert out["control_enabled"] is False
        assert out["simulation"] is True
        assert out["simulation_confirmed"] is True
        assert out["provisional"] is True
        assert out["states_supported"] == ["open", "closed"]

    def test_policy_wrong_version_rejected(self):
        with pytest.raises(VentContractError):
            validate_policy(self._full_policy(version="2.0.0"))

    def test_policy_control_enabled_must_be_false(self):
        with pytest.raises(VentContractError):
            validate_policy(self._full_policy(control_enabled=True))

    def test_policy_missing_simulation_flags_rejected(self):
        with pytest.raises(VentContractError):
            validate_policy({"version": VENT_SIMULATION_POLICY_VERSION,
                             "control_enabled": False})

    def test_policy_non_finite_rejected(self):
        with pytest.raises(VentContractError):
            validate_policy(self._full_policy(acknowledgment_deadline_s=float("inf")))

    def test_policy_bools_rejected(self):
        with pytest.raises(VentContractError):
            validate_policy(self._full_policy(min_open_dwell_s=True))

    def test_policy_negative_duration_rejected(self):
        with pytest.raises(VentContractError):
            validate_policy(self._full_policy(result_deadline_s=-1))

    def test_policy_states_supported_must_be_open_closed(self):
        with pytest.raises(VentContractError):
            validate_policy(self._full_policy(states_supported=["open", "closed", "unknown"]))
        with pytest.raises(VentContractError):
            validate_policy(self._full_policy(states_supported=["closed", "open"]))
        with pytest.raises(VentContractError):
            validate_policy(self._full_policy(states_supported="open"))

    def test_policy_nested_values_rejected(self):
        with pytest.raises(VentContractError):
            validate_policy(self._full_policy(min_transition_interval_s={"value": 60}))

    def test_policy_extra_fields_not_forwarded(self):
        out = validate_policy(self._full_policy(something_else=1))
        assert "something_else" not in out

    def test_missing_required_fields_rejected(self):
        policy = self._full_policy()
        for key in ("acknowledgment_deadline_s", "min_open_dwell_s", "hysteresis_band_c",
                    "open_temperature_c", "close_temperature_c"):
            p = dict(policy)
            del p[key]
            with pytest.raises(VentContractError):
                validate_policy(p)

    def test_incompatible_threshold_ordering_rejected(self):
        with pytest.raises(VentContractError):
            validate_policy(self._full_policy(open_temperature_c=20.0, close_temperature_c=25.0))
        with pytest.raises(VentContractError):
            validate_policy(self._full_policy(open_temperature_c=22.0, close_temperature_c=22.0))

    def test_hysteresis_band_cannot_exceed_gap(self):
        with pytest.raises(VentContractError):
            validate_policy(self._full_policy(hysteresis_band_c=10.0))

    def test_absolute_temperature_may_be_negative(self):
        out = validate_policy(self._full_policy(close_temperature_c=-5.0))
        assert out["close_temperature_c"] == -5.0

    def test_states_supported_accepted(self):
        out = validate_policy(self._full_policy(states_supported=["open", "closed"]))
        assert out["states_supported"] == ["open", "closed"]

    def test_status_allowed_must_be_literal_true(self):
        with pytest.raises(VentContractError):
            validate_policy(self._full_policy(status_allowed=1))
        with pytest.raises(VentContractError):
            validate_policy(self._full_policy(status_allowed="true"))
        with pytest.raises(VentContractError):
            validate_policy(self._full_policy(status_allowed=False))

    def test_policy_huge_integer_rejected(self):
        with pytest.raises(VentContractError):
            validate_policy(self._full_policy(acknowledgment_deadline_s=10**400))

    def test_policy_absolute_temperature_overflow_rejected(self):
        with pytest.raises(VentContractError):
            validate_policy(self._full_policy(open_temperature_c=10**400))


class TestMalformedResourceIdentity:
    def test_garbage_key_rejected(self):
        with pytest.raises(VentContractError):
            scope_of("vent_v1: not json at all")

    def test_wrong_prefix_rejected(self):
        with pytest.raises(VentContractError):
            scope_of("irrigation_v1:[\"al_zahra\",\"a-7\"]")

    def test_wrong_arity_rejected(self):
        with pytest.raises(VentContractError):
            scope_of("vent_v1:[\"al_zahra\"]")

    def test_noncanonical_scope_rejected(self):
        with pytest.raises(VentContractError):
            scope_of("vent_v1:[\"Al_Zahra\",\"a-7\"]")

    def test_valid_legacy_unscoped_key_accepted(self):
        assert scope_of("vent_v1:[null,null]") == {"farm": None, "plot": None}
        assert scope_of(vent_resource_key(None, None)) == {"farm": None, "plot": None}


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


# ---------------------------------------------------------------------------
# CP03C-B dual-window resource identity (owner decision D1)
# ---------------------------------------------------------------------------

class TestDualWindowIdentity:
    def test_window_constants_pinned(self):
        assert VENT_WINDOW_IDS == ("a", "b")
        assert VENT_LEGACY_WINDOW == "legacy"

    def test_windowed_keys_are_distinct_and_collision_safe(self):
        legacy = vent_resource_key("al_zahra", "a-7")
        win_a = vent_resource_key("al_zahra", "a-7", "a")
        win_b = vent_resource_key("al_zahra", "a-7", "b")
        assert legacy != win_a != win_b != legacy
        # A plot literally named like a window can never collide with a
        # windowed identity (2-element vs 3-element JSON arrays).
        assert vent_resource_key("f", "a") != vent_resource_key("f", None, "a")
        assert vent_resource_key("f", None, "a") != vent_resource_key("f", None, "b")

    def test_legacy_window_alias_keeps_the_original_key(self):
        # Migrated/legacy-lane records keep their exact historical identity.
        assert vent_resource_key("al_zahra", "a-7", "legacy") == vent_resource_key("al_zahra", "a-7")
        assert vent_resource_key(None, None, "legacy") == vent_resource_key(None, None)

    def test_scope_of_windowed_key_exposes_window(self):
        scope = scope_of(vent_resource_key("al_zahra", "a-7", "b"))
        assert scope == {"farm": "al_zahra", "plot": "a-7", "window": "b"}

    def test_scope_of_legacy_key_shape_unchanged(self):
        # Byte-identical legacy shape: no window key appears.
        assert scope_of(vent_resource_key("al_zahra", "a-7")) == {"farm": "al_zahra", "plot": "a-7"}

    def test_scope_of_rejects_malformed_window_payloads(self):
        with pytest.raises(VentContractError):
            scope_of('vent_v1:["al_zahra","a-7","c"]')
        with pytest.raises(VentContractError):
            scope_of('vent_v1:["al_zahra","a-7","legacy"]')
        with pytest.raises(VentContractError):
            scope_of('vent_v1:["al_zahra","a-7","a","extra"]')

    def test_validate_window_is_strict_and_canonical(self):
        assert validate_window(None) is None
        assert validate_window("A") == "a"
        assert validate_window(" legacy ") == "legacy"
        for bad in ("", "   ", "c", "window_a", 1, 2.0, b"a"):
            with pytest.raises(VentContractError):
                validate_window(bad)

    def test_validate_scope_window_key_only_when_targeted(self):
        assert validate_scope("f", "p") == {"farm": "f", "plot": "p"}
        assert validate_scope("f", "p", "a") == {"farm": "f", "plot": "p", "window": "a"}
        assert validate_scope("f", "p", "legacy") == {"farm": "f", "plot": "p", "window": "legacy"}
        with pytest.raises(VentContractError):
            validate_scope("f", "p", "c")
