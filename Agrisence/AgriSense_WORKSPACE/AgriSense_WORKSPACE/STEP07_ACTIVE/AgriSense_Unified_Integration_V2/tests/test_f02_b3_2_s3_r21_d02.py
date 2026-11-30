"""R21 D02: finite pump-create max_run_s path proof.

These tests exercise software-only PumpSimulation creation and the exact
``irrigation.dose.max_run_s`` input. They make no claim about agronomic
validity, physical provenance, or pump actuation.
"""
from __future__ import annotations

import copy
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest


CONSUMER = "pump_create"
PATH = "irrigation.dose.max_run_s"
FEATURE = "rule4.dose_max_run_s"
PATTERN = r"^irrigation\.dose\.max_run_s$"
FAMILY = "pump_create_dose_max_run_s"
CATEGORY = "dose_configuration"
SOURCE_SCOPE = (
    "caller declaration, not authenticated physical calibration or delivery; "
    "resource scope normalized by pump service"
)
AUTHORITY = (
    "software-only lifecycle; authorization is recomputed and constrained by "
    "server policy and simulated ledger, never physical actuation"
)

EXPECTED = {
    "feature": FEATURE,
    "category": CATEGORY,
    "contract_family": FAMILY,
    "representation": "finite int or float excluding bool",
    "quantity": None,
    "unit": "s",
    "applicability": "required",
    "validation": (
        "first operation requires finite positive operational limit; persisted "
        "policy supersedes caller value; active cycle budget cannot widen"
    ),
    "missing_behavior": (
        "missing or invalid first-operation limit rejects; persisted valid "
        "policy supplies effective limit"
    ),
}

NODE_NAMES = (
    "test_d02_independent_actual_create_limit_oracle",
    "test_d02_audit_gate_requires_exact_nodes_and_non_skipped_cases",
    "test_d02_contract_oracle_rejects_row_alias_and_semantic_mutations",
    "test_d02_actual_first_operation_limit_bounds_reservation",
    "test_d02_existing_policy_overrides_absent_or_conflicting_caller_limit",
    "test_d02_missing_or_invalid_first_operation_limit_fails_closed_without_writes",
    "test_d02_all_typed_evidence_rejected_at_actual_create_limit",
)


def check_d02_oracle(matrix: dict) -> bool:
    """Independent expected-to-actual/reverse check for the one D02 field."""
    from preprocessing import feature_compatibility as compat

    rows = [row for row in matrix["s3_contract_coverage"] if row["consumer"] == CONSUMER]
    aliases = [item for item in matrix["path_aliases"] if item["consumer"] == CONSUMER]
    row_hits = [row for row in rows if re.fullmatch(row["path_pattern"], PATH)]
    alias_hits = [item for item in aliases if re.fullmatch(item["pattern"], PATH)]
    assert len(row_hits) == len(alias_hits) == 1
    row, alias = row_hits[0], alias_hits[0]
    assert row["path_pattern"] == PATTERN
    assert alias["pattern"] == PATTERN
    assert row["feature"] == FEATURE
    for key, expected in EXPECTED.items():
        assert row.get(key) == expected, (key, row.get(key), expected)
    assert row["entry_point"] == "services.pump_simulation.PumpSimulation.create_operation"
    assert row["source_method_profile_time_quality_scope"] == SOURCE_SCOPE
    assert row["authority_restriction"] == AUTHORITY
    assert matrix["contracts"][FEATURE]["category"] == CATEGORY
    assert alias["feature"] == FEATURE
    assert compat._consumer_feature(CONSUMER, PATH) == FEATURE
    # Reverse membership is deliberately limited to D02's exact concrete row.
    assert [(item["path_pattern"], item["feature"]) for item in rows
            if item["path_pattern"] == PATTERN] == [(PATTERN, FEATURE)]
    assert [(item["pattern"], item["feature"]) for item in aliases
            if item["pattern"] == PATTERN] == [(PATTERN, FEATURE)]
    for name in NODE_NAMES:
        assert f"tests/test_f02_b3_2_s3_r21_d02.py::{name}" in row["test"].split("; ")
    return True


def test_d02_independent_actual_create_limit_oracle():
    from preprocessing.feature_compatibility import _feature_matrix

    assert check_d02_oracle(_feature_matrix())


@pytest.mark.parametrize(
    "mutation",
    (
        "row_removed", "row_duplicated", "row_pattern", "feature", "family",
        "category", "representation", "quantity", "unit", "entry_point",
        "source_scope", "authority", "applicability", "validation",
        "missing_behavior", "matrix_category", "alias_removed",
        "alias_wrong_feature", "alias_competing",
    ),
)
def test_d02_contract_oracle_rejects_row_alias_and_semantic_mutations(monkeypatch, mutation):
    from preprocessing import feature_compatibility as compat

    matrix = copy.deepcopy(compat._feature_matrix())
    row = next(item for item in matrix["s3_contract_coverage"]
               if item["consumer"] == CONSUMER and item["path_pattern"] == PATTERN)
    alias = next(item for item in matrix["path_aliases"]
                 if item["consumer"] == CONSUMER and item["pattern"] == PATTERN)
    if mutation == "row_removed":
        matrix["s3_contract_coverage"].remove(row)
    elif mutation == "row_duplicated":
        matrix["s3_contract_coverage"].append(copy.deepcopy(row))
    elif mutation == "row_pattern":
        row["path_pattern"] = "^not-the-D02-path$"
    elif mutation == "feature":
        row["feature"] = "rule4.dose_dose_ml"
    elif mutation == "matrix_category":
        matrix["contracts"][FEATURE]["category"] = "mutated D02 category"
    elif mutation == "source_scope":
        row["source_method_profile_time_quality_scope"] = "mutated D02 source/scope"
    elif mutation == "authority":
        row["authority_restriction"] = "mutated D02 authority"
    elif mutation == "entry_point":
        row["entry_point"] = "services.other.PumpSimulation.create_operation"
    elif mutation in ("family", "category", "representation", "quantity", "unit", "applicability", "validation", "missing_behavior"):
        key = "contract_family" if mutation == "family" else mutation
        row[key] = "mutated D02 semantic"
    elif mutation == "alias_removed":
        matrix["path_aliases"].remove(alias)
    elif mutation == "alias_wrong_feature":
        alias["feature"] = "rule4.dose_dose_ml"
    elif mutation == "alias_competing":
        matrix["path_aliases"].append({**alias, "feature": "rule4.dose_dose_ml"})
    monkeypatch.setattr(compat, "_feature_matrix", lambda: matrix)
    with pytest.raises((AssertionError, ValueError)):
        check_d02_oracle(matrix)


def test_d02_audit_gate_requires_exact_nodes_and_non_skipped_cases(tmp_path):
    import runpy

    root = Path(__file__).resolve().parents[1]
    audit = runpy.run_path(str(root / "docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py"))
    group = "d02_pump_create_run_limit"
    suite, nodes = audit["R11_CONSUMER_GROUPS"][group]
    assert suite == "test_f02_b3_2_s3_r21_d02"
    assert nodes == NODE_NAMES
    assert audit["PROOF_MANIFEST"][suite] == (
        39, "80eedb7957c026f42965fece43b0da0eec6784314a454818906fdb6eb564099b"
    )
    assert "tests/test_f02_b3_2_s3_r21_d02.py" in audit["EXTRA_PROOF_TESTS"]
    assert group in audit["R11_REQUIRED_PROOF_GROUPS"]
    spec = {group: (suite, nodes)}
    result = tmp_path / "d02-audit-gate.xml"

    def write(omit=None, skipped=None):
        cases = []
        for node in nodes:
            if node == omit:
                continue
            state = "<skipped/>" if node == skipped else ""
            cases.append(f'<testcase classname="tests.{suite}" name="{node}">{state}</testcase>')
        result.write_text("<testsuites><testsuite>" + "".join(cases) + "</testsuite></testsuites>", encoding="utf-8")

    write()
    assert audit["r10_consumer_group_issues"](result, spec, required=(group,)) == []
    write(omit=nodes[-1])
    assert any(f"missing {nodes[-1]}" in issue
               for issue in audit["r10_consumer_group_issues"](result, spec, required=(group,)))
    write(skipped=nodes[-1])
    assert any(f"{nodes[-1]} skipped" in issue
               for issue in audit["r10_consumer_group_issues"](result, spec, required=(group,)))


def _store_and_sim(tmp_path):
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation

    store = GreenhouseStore(str(tmp_path / "d02-pump-create.sqlite3"))
    return store, PumpSimulation(store)


def _request(sim, irrigation, *, event_id, now):
    return sim.create_operation(
        event_id=event_id,
        farm="al_zahra",
        plot="D02-test",
        crop="tomato",
        stage="vegetative",
        environment="open_field",
        irrigation=irrigation,
        simulation=True,
        simulation_confirmed=True,
        now=now,
    )


def _tables(store):
    with store._connect() as conn:
        return tuple(
            conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in (
                "pump_simulation_policies", "pump_simulation_operations",
                "pump_simulation_cycles", "pump_simulation_events",
            )
        )


def test_d02_actual_first_operation_limit_bounds_reservation(tmp_path):
    from test_m3_d_pump_simulation import _irrigation_block

    now = datetime.now(timezone.utc)
    store, sim = _store_and_sim(tmp_path)
    irrigation = _irrigation_block(now)
    irrigation["dose"]["max_run_s"] = 40
    operation = _request(sim, irrigation, event_id="d02-first", now=now)

    assert operation["status"] == "command_created"
    assert operation["max_run_s"] == 40.0
    assert operation["authorized_runtime_s"] == 40.0
    assert operation["estimated_run_s"] <= 40.0
    assert operation["reservation_ml"] <= 40.0 * operation["nominal_flow_ml_per_min"] / 60.0
    assert operation["authorization"]["policy"]["max_run_s"] == 40.0
    policy = sim.get_policy(operation["resource_key"], now=now)
    assert policy["max_run_s"] == 40.0
    assert _tables(store) == (1, 1, 1, 1)
    assert operation["physical_pump_command"] is False
    assert operation["actuation_enabled"] is False


@pytest.mark.parametrize("caller_limit", ("absent", 20, True))
def test_d02_existing_policy_overrides_absent_or_conflicting_caller_limit(tmp_path, caller_limit):
    from services.pump_simulation import resource_key
    from test_m3_d_pump_simulation import FARM, _irrigation_block

    now = datetime.now(timezone.utc)
    store, sim = _store_and_sim(tmp_path)
    first_irrigation = _irrigation_block(now)
    first_irrigation["dose"]["max_run_s"] = 100
    first = _request(sim, first_irrigation, event_id="d02-first-policy", now=now)
    key = resource_key(FARM, "D02-test")
    assert sim.get_policy(key, now=now)["max_run_s"] == 100.0

    # End the first software reservation, leaving its ledger history intact.
    cancelled = sim.transition(
        first["operation_id"], event_type="cancel", event_id="d02-cancel-first",
        expected_version=first["version"], farm=FARM, plot="D02-test",
        now=now + timedelta(seconds=1), evidence={"reason": "bounded D02 test"},
        simulation=True, simulation_confirmed=True,
    )
    assert cancelled["status"] == "cancelled"
    assert cancelled["uncertain_ml"] == first["reservation_ml"]

    # On the next create, the existing server policy wins even if the
    # caller omits max_run_s or makes a conflicting/invalid claim.
    irrigation = _irrigation_block(now + timedelta(seconds=2))
    if caller_limit == "absent":
        del irrigation["dose"]["max_run_s"]
    else:
        irrigation["dose"]["max_run_s"] = caller_limit
    operation = _request(sim, irrigation, event_id="d02-existing-policy", now=now + timedelta(seconds=2))

    assert operation["max_run_s"] == 100.0
    assert operation["authorized_runtime_s"] <= 100.0
    assert operation["estimated_run_s"] > 20.0
    assert operation["authorization"]["policy"]["max_run_s"] == 100.0
    assert sim.get_policy(key, now=now + timedelta(seconds=2))["max_run_s"] == 100.0
    assert operation["physical_pump_command"] is False
    assert operation["actuation_enabled"] is False


@pytest.mark.parametrize(
    "case,value",
    (
        ("missing", None), ("none", None), ("bool", True), ("zero", 0),
        ("negative", -1), ("nan", float("nan")), ("infinity", float("inf")),
        ("string", "40"), ("overflow", 10**400),
    ),
)
def test_d02_missing_or_invalid_first_operation_limit_fails_closed_without_writes(tmp_path, case, value):
    from services.pump_simulation import PumpSimulationError
    from test_m3_d_pump_simulation import _irrigation_block

    now = datetime.now(timezone.utc)
    store, sim = _store_and_sim(tmp_path)
    irrigation = _irrigation_block(now)
    if case == "missing":
        del irrigation["dose"]["max_run_s"]
    else:
        irrigation["dose"]["max_run_s"] = value
    with pytest.raises((PumpSimulationError, ValueError)):
        _request(sim, irrigation, event_id=f"d02-invalid-{case}", now=now)
    assert _tables(store) == (0, 0, 0, 0)


@pytest.mark.parametrize("carrier", ("SourceEvidence", "Quantity", "MeasurementResult", "SimulationEvidence", "DailyIntegral"))
def test_d02_all_typed_evidence_rejected_at_actual_create_limit(tmp_path, monkeypatch, carrier):
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation
    from test_f02_b3_2_s2_r1 import all_wrappers

    evidence = all_wrappers()[carrier]
    store = GreenhouseStore(str(tmp_path / "d02-typed.sqlite3"))
    sim = PumpSimulation(store)
    monkeypatch.setattr(store, "_connect", lambda: (_ for _ in ()).throw(AssertionError("database reached before typed guard")))
    irrigation = {"dose": {"max_run_s": evidence}}
    with pytest.raises(EvidenceNotEligible) as caught:
        _request(sim, irrigation, event_id="typed", now=datetime.now(timezone.utc))
    assert caught.value.path == PATH
    assert caught.value.decision.evidence is evidence
    assert caught.value.decision.consumer_feature == FEATURE
    assert caught.value.decision.actuator_authorized is False
    assert caught.value.decision.physical_model_eligible is False
