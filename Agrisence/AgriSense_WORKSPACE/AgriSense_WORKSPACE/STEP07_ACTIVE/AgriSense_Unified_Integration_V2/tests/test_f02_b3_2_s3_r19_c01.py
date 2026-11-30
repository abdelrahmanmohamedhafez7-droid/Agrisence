"""R19 C01: bounded actual workflow semantics for dose_ml and feedback flag.

This proof covers only the two named _independent_rule4 input paths. It does
not close the irrigation consumer, the nine-consumer/global mapping obligations,
scientific compatibility, production actuation, or any physical-source claim.
"""
from __future__ import annotations

import copy
from datetime import datetime, timezone
import inspect
import re

import pytest

from preprocessing import feature_compatibility as compat


C01_EXPECTED = {
    "args[0].dose.dose_ml": {
        "feature": "rule4.dose_dose_ml",
        "category": "dose_configuration",
        "contract_family": "workflow_dose_dose_ml",
        "representation": "finite int or float excluding bool",
        "quantity": None,
        "unit": "mL",
        "applicability": "required",
        "validation": "caller dose amount is passed to Rule4 and must be finite positive when evaluated; simulation policy initialization also validates it",
        "missing_behavior": "missing/invalid caller dose prevents a valid evaluated decision",
        "source_method_profile_time_quality_scope": "caller declaration; not authenticated calibration, physical source, or confirmed delivery; scope resolved against WorkflowRequest",
        "authority_restriction": "evaluate-only; no pump command, lifecycle transition, reservation, event or accounting write",
        "disposition": "PARTIAL_PENDING_INDEPENDENT_REVIEW",
        "source": "unverified",
    },
    "args[0].require_flow_feedback": {
        "feature": "s3.irrigation_require_flow_feedback",
        "category": "safety_configuration",
        "contract_family": "workflow_feedback_requirement",
        "representation": "boolean or None",
        "quantity": None,
        "unit": None,
        "applicability": "optional",
        "validation": "literal boolean validated before forwarding; feedback check matters after prior dose",
        "missing_behavior": "omitted or None defaults false; invalid claim rejected; absent volume faults when required",
        "source_method_profile_time_quality_scope": "caller declaration; not authenticated calibration, physical source, or confirmed delivery; scope resolved against WorkflowRequest",
        "authority_restriction": "evaluate-only; no pump command, lifecycle transition, reservation, event or accounting write",
        "disposition": "PARTIAL_PENDING_INDEPENDENT_REVIEW",
        "source": "declared or simulated; not verified physical evidence",
    },
}


def assert_c01_contract(matrix, *, actual_resolver: bool = False):
    """Independently pin exact ledger metadata and both directions of binding."""
    from api.unified_workflow import _independent_rule4

    assert tuple(inspect.signature(_independent_rule4).parameters) == ("item",)
    rows = [row for row in matrix["s3_contract_coverage"] if row["consumer"] == "irrigation"]
    aliases = [alias for alias in matrix["path_aliases"] if alias["consumer"] == "irrigation"]
    for path, expected in C01_EXPECTED.items():
        matches = [row for row in rows if re.fullmatch(row["path_pattern"], path)]
        assert len(matches) == 1, path
        row = matches[0]
        for key in (
            "feature", "category", "contract_family", "representation", "quantity", "unit",
            "applicability", "validation", "missing_behavior",
            "source_method_profile_time_quality_scope", "authority_restriction", "disposition",
        ):
            assert row.get(key) == expected[key], (path, key, row.get(key))
        assert row.get("entry_point") == "api.unified_workflow._independent_rule4"
        assert row.get("test")

        # The resolver uses regex search, so test every matching alias, not only
        # full-match aliases. Also require a reverse inventory for each feature.
        matching_aliases = [alias for alias in aliases if re.search(alias["pattern"], path)]
        assert len(matching_aliases) == 1, path
        assert matching_aliases[0]["feature"] == expected["feature"], path
        reverse = [alias for alias in aliases if alias["feature"] == expected["feature"]]
        assert len(reverse) == 1 and re.fullmatch(reverse[0]["pattern"], path), path

        contract = matrix["contracts"][expected["feature"]]
        assert contract["category"] == expected["category"]
        assert contract["unit"] == expected["unit"]
        assert contract["source"] == expected["source"]
        assert contract["method"] == "not established"
        assert contract["input_type"] == "finite scalar or typed evidence for assessment only"
        assert contract["compatibility_role"] == "non_measurement"
        assert contract["scientific_evidence"] == "legacy code contract only; physical compatibility not established"
        assert contract["execution_restriction"] == "typed B3.1 evidence unavailable for execution; physical authority false"
        if actual_resolver:
            assert compat._consumer_feature("irrigation", path) == expected["feature"]

    if actual_resolver:
        assert compat._consumer_feature("irrigation", "args[0].dose.dose_ml_extra") == "irrigation.unmapped_input"
    return True


def test_c01_exact_family_metadata_and_bidirectional_actual_bindings():
    assert_c01_contract(compat._feature_matrix(), actual_resolver=True)


@pytest.mark.parametrize(
    "path,field",
    [
        ("args[0].dose.dose_ml", "contract_family"),
        ("args[0].dose.dose_ml", "validation"),
        ("args[0].dose.dose_ml", "missing_behavior"),
        ("args[0].dose.dose_ml", "representation"),
        ("args[0].require_flow_feedback", "contract_family"),
        ("args[0].require_flow_feedback", "validation"),
        ("args[0].require_flow_feedback", "missing_behavior"),
        ("args[0].require_flow_feedback", "applicability"),
    ],
)
def test_c01_exact_contract_oracle_rejects_metadata_mutations(path, field):
    matrix = copy.deepcopy(compat._feature_matrix())
    row = next(
        row for row in matrix["s3_contract_coverage"]
        if row["consumer"] == "irrigation" and re.fullmatch(row["path_pattern"], path)
    )
    row[field] = "mutated C01 contract"
    with pytest.raises(AssertionError):
        assert_c01_contract(matrix)


def test_c01_wrong_static_binding_is_detected_by_oracle(monkeypatch):
    path = "args[0].dose.dose_ml"
    matrix = copy.deepcopy(compat._feature_matrix())
    alias = next(
        alias for alias in matrix["path_aliases"]
        if alias["consumer"] == "irrigation" and re.fullmatch(alias["pattern"], path)
    )
    alias["feature"] = "rule4.dose_wait_s"
    monkeypatch.setattr(compat, "_feature_matrix", lambda: matrix)
    assert compat._consumer_feature("irrigation", path) == "rule4.dose_wait_s"
    with pytest.raises(AssertionError):
        assert_c01_contract(matrix, actual_resolver=True)


def test_c01_competing_static_binding_is_rejected_by_actual_resolver(monkeypatch):
    path = "args[0].require_flow_feedback"
    matrix = copy.deepcopy(compat._feature_matrix())
    matrix["path_aliases"].append({
        "consumer": "irrigation",
        "pattern": r"^args\[0\]\.require_flow_feedback$",
        "feature": "rule4.dose_dose_ml",
    })
    monkeypatch.setattr(compat, "_feature_matrix", lambda: matrix)
    with pytest.raises(ValueError, match="ambiguous compatibility mapping for irrigation"):
        compat._consumer_feature("irrigation", path)
    with pytest.raises(AssertionError):
        assert_c01_contract(matrix, actual_resolver=True)


@pytest.mark.parametrize("path", list(C01_EXPECTED))
@pytest.mark.parametrize("carrier_name", [
    "SourceEvidence", "Quantity", "MeasurementResult", "SimulationEvidence", "DailyIntegral",
])
def test_c01_all_typed_carriers_reject_at_exact_actual_workflow_path(
    tmp_path, monkeypatch, path, carrier_name,
):
    feature = C01_EXPECTED[path]["feature"]
    import api.app as api_module
    from api.unified_workflow import WorkflowRequest, _independent_rule4
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from services.persistence import GreenhouseStore
    from test_f02_b3_2_s2_r1 import all_wrappers

    evidence = all_wrappers()[carrier_name]
    store = GreenhouseStore(str(tmp_path / "c01-carrier.sqlite3"))
    monkeypatch.setattr(api_module, "store", store)

    def forbidden_database_access(*_args, **_kwargs):
        pytest.fail("typed C01 evidence reached storage before the compatibility guard")

    monkeypatch.setattr(store, "_connect", forbidden_database_access)
    irrigation = {"dose": {"dose_ml": evidence}} if path == "args[0].dose.dose_ml" else {
        "require_flow_feedback": evidence,
    }
    item = WorkflowRequest(
        environment="open_field", scenario="monitor_existing_crop", crop="tomato",
        farm="al_zahra", plot="A-7", irrigation=irrigation,
    )
    with pytest.raises(EvidenceNotEligible) as exc:
        _independent_rule4(item)
    assert exc.value.path == path
    assert exc.value.decision.consumer_feature == feature
    assert exc.value.decision.evidence is evidence
    assert exc.value.decision.dimensional_status == "non_measurement"
    assert "typed_evidence_at_non_measurement_field" in exc.value.decision.reasons
    assert not exc.value.decision.physical_model_eligible
    assert not exc.value.decision.actuator_authorized


def _new_store(tmp_path, monkeypatch):
    import api.app as api_module
    from services.persistence import GreenhouseStore

    store = GreenhouseStore(str(tmp_path / "c01-workflow.sqlite3"))
    monkeypatch.setattr(api_module, "store", store)
    monkeypatch.setattr(api_module, "_trusted_farm_timezone", lambda _farm: None)
    return store


def _block(now, *, dose_ml=150):
    from test_m3_d_safety_contracts import _mk_block, _tank

    block = _mk_block(now, water_source=_tank(now), moisture_vwc=20.0)
    block["dose"]["dose_ml"] = dose_ml
    block.update(simulation=True, simulation_confirmed=True)
    return block


def _item(block):
    from api.unified_workflow import WorkflowRequest

    return WorkflowRequest(
        environment="open_field", scenario="monitor_existing_crop", crop="tomato",
        stage="vegetative", farm="al_zahra", plot="A-7", irrigation=block,
    )


def test_c01_valid_dose_ml_controls_actual_evaluate_only_output(tmp_path, monkeypatch):
    from api.unified_workflow import _independent_rule4
    from test_f02_b3_2_s3_r2 import dump

    now = datetime.now(timezone.utc)
    store = _new_store(tmp_path, monkeypatch)
    before = dump(store)
    out = _independent_rule4(_item(_block(now, dose_ml=137)))
    assert out["evaluated"] is True
    assert out["details"]["decision"] == "irrigate_recommended"
    assert out["details"]["dose_ml"] == 137.0
    assert out["simulated"] is True
    assert out["pump_command_sent"] is False
    assert dump(store) == before


@pytest.mark.parametrize(
    "case,value",
    [
        ("missing", None),
        ("boolean", True),
        ("zero", 0),
        ("nonfinite", float("inf")),
        ("nonnumeric", "137"),
    ],
)
def test_c01_missing_or_invalid_dose_ml_cannot_yield_valid_decision(tmp_path, monkeypatch, case, value):
    from api.unified_workflow import _independent_rule4
    from test_f02_b3_2_s3_r2 import dump

    now = datetime.now(timezone.utc)
    store = _new_store(tmp_path, monkeypatch)
    before = dump(store)
    block = _block(now)
    if case == "missing":
        del block["dose"]["dose_ml"]
    else:
        block["dose"]["dose_ml"] = value
    out = _independent_rule4(_item(block))
    assert out["evaluated"] is True
    assert out["details"]["decision"] == "insufficient_data"
    assert out["status"] == "insufficient_data"
    assert not out["pump_command_sent"]
    if case == "missing":
        assert "dose_ml" in out["missing"]
    else:
        assert "dose_config" in out["missing"]
    assert dump(store) == before


def test_c01_invalid_raw_feedback_flag_is_rejected_before_storage(tmp_path, monkeypatch):
    import api.app as api_module
    from api.unified_workflow import IrrigationInputError, _independent_rule4
    from services.persistence import GreenhouseStore

    store = GreenhouseStore(str(tmp_path / "c01-invalid-feedback.sqlite3"))
    monkeypatch.setattr(api_module, "store", store)
    block = _block(datetime.now(timezone.utc))
    block["require_flow_feedback"] = "false"

    def forbidden_database_access(*_args, **_kwargs):
        pytest.fail("invalid raw feedback flag reached storage")

    monkeypatch.setattr(store, "_connect", forbidden_database_access)
    with pytest.raises(IrrigationInputError, match="require_flow_feedback must be a boolean"):
        _independent_rule4(_item(block))


def test_c01_feedback_default_and_actual_previous_dose_dependencies(tmp_path, monkeypatch):
    import api.app as api_module
    from api.unified_workflow import _independent_rule4
    from services.pump_simulation import PumpSimulation
    from test_f02_b3_2_s3_r2 import dump
    from test_m3_d_safety_contracts import (
        FARM, PLOT, _full_lifecycle_services, _install_clock, _mk_block, _tank,
    )

    clock = _install_clock(monkeypatch)
    store = _new_store(tmp_path, monkeypatch)
    # Keep this actual prior delivered dose in the isolated test database. It
    # creates the dependency that does not exist on a first operation.
    _full_lifecycle_services(PumpSimulation(store), clock, (FARM, PLOT), "evt-c01-prior-dose")
    clock["advance"](400)
    now = clock["now"]()
    before = dump(store)

    def evaluate(feedback_marker, *, actual_flow_marker=False):
        block = _mk_block(now, water_source=_tank(now), moisture_vwc=22.0)
        block.update(simulation=True, simulation_confirmed=True)
        if feedback_marker != "absent":
            block["require_flow_feedback"] = feedback_marker
        if actual_flow_marker:
            block["actual_flow_ml"] = 148.0
        return _independent_rule4(_item(block))

    # Absent, explicit None, and explicit False are the same optional default.
    for flag in ("absent", None, False):
        out = evaluate(flag)
        assert out["evaluated"] is True
        assert out["details"]["decision"] == "irrigate_recommended"
        assert out["pump_command_sent"] is False
        assert out["simulated"] is True

    # After the real prior dose, True without delivered-volume evidence fails
    # closed; a matching delivered-volume claim satisfies the advisory check.
    missing_flow = evaluate(True)
    assert missing_flow["details"]["decision"] == "flow_fault"
    assert "flow_feedback" in missing_flow["missing"]
    assert missing_flow["pump_command_sent"] is False

    valid_flow = evaluate(True, actual_flow_marker=True)
    assert valid_flow["details"]["decision"] == "irrigate_recommended"
    assert valid_flow["details"]["flow_feedback"] == "ok"
    assert valid_flow["pump_command_sent"] is False
    assert dump(store) == before
    assert api_module.store is store
