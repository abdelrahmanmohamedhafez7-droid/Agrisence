"""CP04 -- versioned consumer contracts through a compatible client-adapter replacement."""
from __future__ import annotations

import pytest

from services.g05 import constants
from services.g05.transport import run_cp04


@pytest.fixture(scope="module")
def campaign(tmp_path_factory):
    return run_cp04(tmp_path_factory.mktemp("cp04"))


def test_the_telemetry_contract_refuses_unknown_versions_and_bad_frames(campaign):
    controls = campaign["controls"]
    assert controls["baseline"]["schema_version"] == "1.0"
    for name in ("unknown_schema_version", "downgrade_attempt", "missing_unit",
                 "non_finite_value", "stale_frame", "future_frame", "unknown_quality",
                 "missing_device", "boolean_sequence"):
        assert controls[name]["refused"] is True, name


def test_the_adapter_swap_yields_an_identical_domain_result(campaign):
    controls = campaign["controls"]
    assert controls["domain_result_identical"]["identical"] is True
    assert controls["no_rescaling"]["unchanged"] is True
    assert controls["v2_rejects_unknown_version"]["no_silent_downgrade"] is True


def test_the_external_api_contract_is_stable_across_the_swap(campaign):
    after = campaign["controls"]["api_contract_after_adapter_swap"]
    assert after["unchanged"] is True
    assert campaign["scope"]["production_gateway_replaced"] is False
    assert campaign["scope"]["database_engine_migrated"] is False


def test_authorization_survives_the_swap(campaign):
    controls = campaign["controls"]
    assert controls["authorization_history_preserved"]["unchanged"] is True
    assert controls["authorization_anonymous_refused"]["refused"] is True
    assert controls["authorization_cross_scope_read_refused"]["refused"] is True
    assert controls["authorization_missing_scope_refused"]["refused"] is True
    assert controls["authorization_asset_delete_by_viewer_a"]["refused"] is True


def test_the_physical_boundary_is_untouched(campaign):
    controls = campaign["controls"]
    assert controls["disabled_ingest_refused"]["refused"] is True
    assert controls["disabled_actuation_refused"]["refused"] is True
    assert controls["simulation_mode"]["actuation_enabled_false_everywhere"] is True
    assert campaign["controls_failed"] == []
