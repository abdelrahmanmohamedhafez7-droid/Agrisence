"""R22 D03: finite pump-transition delivered_ml path proof.

The tests exercise software-only simulation confirmation, preserve original
transition evidence, and make no claim of physical measurement or actuation.
"""
from __future__ import annotations

import copy
import inspect
import json
import math
import re
import textwrap
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest


CONSUMER = "pump_transition"
PATH = "evidence.delivered_ml"
FEATURE = "rule4.actual_flow_ml"
PATTERN = r"^evidence\.delivered_ml$"
FAMILY = "pump_transition_delivered_volume"
CATEGORY = "measurement"
SOURCE_SCOPE = (
    "declared simulation event context and scope; synthetic or unverified "
    "provenance is not physical calibration"
)
AUTHORITY = (
    "software-only pump lifecycle; simulated confirmation is not a trusted "
    "physical confirmed-dose event"
)
EXPECTED = {
    "feature": FEATURE,
    "category": CATEGORY,
    "contract_family": FAMILY,
    "representation": "finite positive numeric excluding bool",
    "quantity": "water_volume",
    "unit": "mL",
    "applicability": "required on confirm",
    "validation": (
        "positive finite volume compared with immutable authorization, "
        "reservation and policy hard caps"
    ),
    "missing_behavior": (
        "missing/invalid rejects; excess or inconsistent delivery faults "
        "rather than physical confirmation"
    ),
}
EXPECTED_MANIFEST = (43, "3ac345d69875a67c91cd2c1dcc7c354c18e7fc9e952a86a59fb3108e6d07f390")
NODE_NAMES = (
    "test_d03_independent_actual_confirm_volume_contract_oracle",
    "test_d03_audit_gate_requires_exact_nodes_and_non_skipped_cases",
    "test_d03_contract_oracle_rejects_mapping_semantics_and_manifest_mutations",
    "test_d03_actual_valid_delivery_confirms_and_persists_original_evidence",
    "test_d03_missing_or_invalid_delivery_rejects_without_mutation",
    "test_d03_delivery_scope_version_metadata_and_replay_intersections",
    "test_d03_all_typed_evidence_rejected_at_delivery_path_before_database",
    "test_d03_delivery_on_cancel_is_not_a_confirmed_delivery",
    "test_d03_nonfinite_delivery_http_is_controlled_422",
    "test_d03_delivery_error_normalization_omission_recreates_http_500",
)


def check_d03_oracle(matrix: dict) -> bool:
    """Independent expected-to-actual/reverse check for the D03 field."""
    from preprocessing import feature_compatibility as compat

    rows = [row for row in matrix["s3_contract_coverage"] if row["consumer"] == CONSUMER]
    aliases = [item for item in matrix["path_aliases"] if item["consumer"] == CONSUMER]
    row_hits = [row for row in rows if re.fullmatch(row["path_pattern"], PATH)]
    alias_hits = [item for item in aliases if re.fullmatch(item["pattern"], PATH)]
    assert len(row_hits) == len(alias_hits) == 1
    row, alias = row_hits[0], alias_hits[0]
    assert row["path_pattern"] == PATTERN
    assert alias["pattern"] == PATTERN
    for key, expected in EXPECTED.items():
        assert row.get(key) == expected, (key, row.get(key), expected)
    assert row["entry_point"] == "services.pump_simulation.PumpSimulation.transition"
    assert row["source_method_profile_time_quality_scope"] == SOURCE_SCOPE
    assert row["authority_restriction"] == AUTHORITY
    contract = matrix["contracts"][FEATURE]
    assert (contract["category"], contract["quantity"], contract["unit"]) == (
        CATEGORY, "water_volume", "mL"
    )
    assert alias["feature"] == FEATURE
    assert compat._consumer_feature(CONSUMER, PATH) == FEATURE
    assert [(item["path_pattern"], item["feature"]) for item in rows
            if item["path_pattern"] == PATTERN] == [(PATTERN, FEATURE)]
    assert [(item["pattern"], item["feature"]) for item in aliases
            if item["pattern"] == PATTERN] == [(PATTERN, FEATURE)]
    for name in NODE_NAMES:
        assert f"tests/test_f02_b3_2_s3_r22_d03.py::{name}" in row["test"].split("; ")
    return True


def test_d03_independent_actual_confirm_volume_contract_oracle():
    from preprocessing.feature_compatibility import _feature_matrix

    assert check_d03_oracle(_feature_matrix())


@pytest.mark.parametrize(
    "mutation",
    (
        "row_removed", "row_duplicated", "row_pattern", "feature", "family",
        "category", "representation", "quantity", "unit", "applicability",
        "validation", "missing_behavior", "entry_point", "source_scope",
        "authority", "matrix_category", "alias_removed", "alias_pattern",
        "alias_wrong_feature", "alias_competing",
    ),
)
def test_d03_contract_oracle_rejects_mapping_semantics_and_manifest_mutations(monkeypatch, mutation):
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
        row["path_pattern"] = "^not-the-D03-path$"
    elif mutation == "feature":
        row["feature"] = "rule4.flow"
    elif mutation == "matrix_category":
        matrix["contracts"][FEATURE]["category"] = "mutated D03 category"
    elif mutation == "entry_point":
        row["entry_point"] = "services.other.PumpSimulation.transition"
    elif mutation == "source_scope":
        row["source_method_profile_time_quality_scope"] = "mutated D03 source/scope"
    elif mutation == "authority":
        row["authority_restriction"] = "mutated D03 authority"
    elif mutation in (
        "family", "category", "representation", "quantity", "unit",
        "applicability", "validation", "missing_behavior",
    ):
        key = "contract_family" if mutation == "family" else mutation
        row[key] = "mutated D03 semantic"
    elif mutation == "alias_removed":
        matrix["path_aliases"].remove(alias)
    elif mutation == "alias_pattern":
        alias["pattern"] = "^not-the-D03-alias$"
    elif mutation == "alias_wrong_feature":
        alias["feature"] = "rule4.flow"
    elif mutation == "alias_competing":
        matrix["path_aliases"].append({**alias, "feature": "rule4.flow"})
    monkeypatch.setattr(compat, "_feature_matrix", lambda: matrix)
    with pytest.raises((AssertionError, ValueError)):
        check_d03_oracle(matrix)


def test_d03_audit_gate_requires_exact_nodes_and_non_skipped_cases(tmp_path):
    import runpy

    root = Path(__file__).resolve().parents[1]
    audit = runpy.run_path(str(root / "docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py"))
    group = "d03_pump_transition_delivered_volume"
    suite, nodes = audit["R11_CONSUMER_GROUPS"][group]
    assert suite == "test_f02_b3_2_s3_r22_d03"
    assert nodes == NODE_NAMES
    assert audit["PROOF_MANIFEST"][suite] == EXPECTED_MANIFEST
    assert "tests/test_f02_b3_2_s3_r22_d03.py" in audit["EXTRA_PROOF_TESTS"]
    assert group in audit["R11_REQUIRED_PROOF_GROUPS"]
    spec = {group: (suite, nodes)}
    result = tmp_path / "d03-audit-gate.xml"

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


def _prepared(tmp_path):
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation
    from test_m3_d_pump_simulation import _full_run

    base = datetime.now(timezone.utc)
    store = GreenhouseStore(str(tmp_path / "d03-pump-transition.sqlite3"))
    sim = PumpSimulation(store)
    operation, _ = _full_run(sim, now=base)
    return store, sim, operation, base + timedelta(seconds=87)


def _snapshot(store):
    tables = (
        "pump_simulation_policies", "pump_simulation_operations",
        "pump_simulation_cycles", "pump_simulation_events",
    )
    with store._connect() as conn:
        return tuple(
            (table, tuple(tuple(row) for row in conn.execute(f"SELECT * FROM {table}")))
            for table in tables
        )


def test_d03_actual_valid_delivery_confirms_and_persists_original_evidence(tmp_path):
    from test_m3_d_pump_simulation import _confirm, _good_confirm_evidence

    store, sim, operation, confirm_at = _prepared(tmp_path)
    evidence = _good_confirm_evidence(confirm_at, delivered_ml=148.0)
    result = _confirm(sim, operation, now=confirm_at, evidence=evidence)

    assert result["status"] == "confirmed"
    assert result["delivered_ml"] == 148.0
    assert result["reservation_ml"] == 0.0
    assert result["physical_pump_command"] is False
    assert result["actuation_enabled"] is False
    with store._connect() as conn:
        stored_event = conn.execute(
            "SELECT payload, outcome FROM pump_simulation_events WHERE event_id='evt-confirm-1'"
        ).fetchone()
    event = json.loads(stored_event["payload"])
    assert event["event_type"] == "confirm"
    assert event["expected_version"] == operation["version"]
    assert event["evidence"]["delivered_ml"] == 148.0
    assert stored_event["outcome"] == "confirmed"


@pytest.mark.parametrize(
    "case,value",
    (
        ("missing", None), ("none", None), ("boolean", True), ("zero", 0),
        ("negative", -1), ("nan", float("nan")), ("infinity", float("inf")),
        ("string", "148"), ("object", {}), ("overflow", 10**400),
    ),
)
def test_d03_missing_or_invalid_delivery_rejects_without_mutation(tmp_path, case, value):
    from services.pump_simulation import PumpSimulationError
    from test_m3_d_pump_simulation import _confirm, _good_confirm_evidence

    store, sim, operation, confirm_at = _prepared(tmp_path)
    evidence = _good_confirm_evidence(confirm_at)
    if case == "missing":
        del evidence["delivered_ml"]
    else:
        evidence["delivered_ml"] = value
    before = _snapshot(store)
    with pytest.raises(PumpSimulationError, match="delivered_ml"):
        _confirm(sim, operation, now=confirm_at, evidence=evidence)
    assert _snapshot(store) == before


def test_d03_delivery_scope_version_metadata_and_replay_intersections(tmp_path):
    from services.pump_simulation import PumpSimulationError
    from test_m3_d_pump_simulation import _confirm, _good_confirm_evidence

    store, sim, operation, confirm_at = _prepared(tmp_path)
    evidence = _good_confirm_evidence(confirm_at, delivered_ml=148.0)
    before = _snapshot(store)

    with pytest.raises(PumpSimulationError, match="does not match"):
        _confirm(sim, operation, now=confirm_at, evidence=evidence, farm="other-farm")
    assert _snapshot(store) == before
    with pytest.raises(PumpSimulationError, match="version"):
        _confirm(sim, operation, now=confirm_at, evidence=evidence,
                 expected_version=operation["version"] + 1)
    assert _snapshot(store) == before

    stale_time = copy.deepcopy(evidence)
    stale_time["timestamp"] = (confirm_at - timedelta(seconds=3)).isoformat()
    with pytest.raises(PumpSimulationError, match="timestamp"):
        _confirm(sim, operation, now=confirm_at, evidence=stale_time)
    assert _snapshot(store) == before

    inconsistent_duration = copy.deepcopy(evidence)
    inconsistent_duration["execution_duration_s"] = 1000.0
    with pytest.raises(PumpSimulationError, match="execution_duration_s"):
        _confirm(sim, operation, now=confirm_at, evidence=inconsistent_duration)
    assert _snapshot(store) == before

    # The valid recorded 84-second run remains inside its immutable per-op
    # runtime; confirmation and exact replay preserve the original field.
    assert operation["authorized_runtime_s"] >= 84.0
    confirmed = _confirm(
        sim, operation, now=confirm_at, evidence=evidence, event_id="d03-confirm"
    )
    assert confirmed["status"] == "confirmed"
    assert confirmed["delivered_ml"] == 148.0
    after = _snapshot(store)
    duplicate = _confirm(
        sim, operation, now=confirm_at, evidence=evidence, event_id="d03-confirm"
    )
    assert duplicate["duplicate"] is True
    assert _snapshot(store) == after


@pytest.mark.parametrize(
    "carrier",
    ("SourceEvidence", "Quantity", "MeasurementResult", "SimulationEvidence", "DailyIntegral"),
)
def test_d03_all_typed_evidence_rejected_at_delivery_path_before_database(tmp_path, monkeypatch, carrier):
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_s2_r1 import all_wrappers
    from test_m3_d_pump_simulation import _confirm, _good_confirm_evidence

    store, sim, operation, confirm_at = _prepared(tmp_path)
    evidence = _good_confirm_evidence(confirm_at)
    typed = all_wrappers()[carrier]
    evidence["delivered_ml"] = typed
    monkeypatch.setattr(
        store, "_connect",
        lambda: (_ for _ in ()).throw(AssertionError("database reached before typed guard")),
    )
    with pytest.raises(EvidenceNotEligible) as caught:
        _confirm(sim, operation, now=confirm_at, evidence=evidence)
    assert caught.value.path == PATH
    assert caught.value.decision.evidence is typed
    assert caught.value.decision.consumer_feature == FEATURE
    assert caught.value.decision.actuator_authorized is False
    assert caught.value.decision.physical_model_eligible is False


def test_d03_delivery_on_cancel_is_not_a_confirmed_delivery(tmp_path):
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation
    from test_m3_d_pump_simulation import FARM, _create

    base = datetime.now(timezone.utc)
    store = GreenhouseStore(str(tmp_path / "d03-cancel.sqlite3"))
    sim = PumpSimulation(store)
    operation = _create(sim, now=base)
    result = sim.transition(
        operation["operation_id"], event_type="cancel", event_id="d03-cancel",
        expected_version=operation["version"], farm=FARM, plot=operation["plot"],
        now=base + timedelta(seconds=1),
        evidence={"reason": "bounded D03 applicability control", "delivered_ml": 148.0},
        simulation=True, simulation_confirmed=True,
    )
    assert result["status"] == "cancelled"
    assert result["delivered_ml"] == 0.0
    assert result["uncertain_ml"] >= operation["reservation_ml"]
    assert result["physical_pump_command"] is False
    with store._connect() as conn:
        stored_event = conn.execute(
            "SELECT payload, outcome FROM pump_simulation_events WHERE event_id='d03-cancel'"
        ).fetchone()
    event = json.loads(stored_event["payload"])
    assert stored_event["outcome"] == "cancelled"
    assert event["evidence"]["delivered_ml"] == 148.0


@pytest.mark.parametrize("delivered", (float("nan"), float("inf")), ids=("nan", "infinity"))
def test_d03_nonfinite_delivery_http_is_controlled_422(tmp_path, monkeypatch, delivered):
    from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
    import api.app as app
    from test_m3_d_pump_simulation import _confirm, _good_confirm_evidence

    store, sim, operation, confirm_at = _prepared(tmp_path)
    monkeypatch.setattr(app, "pump_sim", sim)
    body = {
        "event_type": "confirm", "event_id": "evt-confirm-1",
        "expected_version": operation["version"], "farm": operation["farm"],
        "plot": operation["plot"], "simulation": True,
        "simulation_confirmed": True,
        "evidence": _good_confirm_evidence(confirm_at, delivered_ml=delivered),
    }
    before = _snapshot(store)
    with TestClient(app.app, raise_server_exceptions=False) as client:
        response = client.post(
            f"/api/v1/pump-simulation/operations/{operation['operation_id']}/transitions",
            content=json.dumps(body), headers={"content-type": "application/json"},
        )
    assert response.status_code == 422, response.text
    assert "delivered_ml" in response.json()["detail"]
    assert _snapshot(store) == before


def test_d03_delivery_error_normalization_omission_recreates_http_500(tmp_path, monkeypatch):
    import api.app as app
    import services.pump_simulation as pump_module
    from fastapi.testclient import TestClient
    from services.pump_simulation import PumpSimulation
    from test_m3_d_pump_simulation import _good_confirm_evidence

    source = textwrap.dedent(inspect.getsource(PumpSimulation.transition))
    guard = '''            delivered_value = evidence.get("delivered_ml") if isinstance(evidence, dict) else None
            if (event_type == "confirm" and isinstance(delivered_value, float)
                    and not math.isfinite(delivered_value)):
                raise PumpSimulationError("confirm evidence delivered_ml must be a finite positive number") from exc'''
    assert source.count(guard) == 1
    namespace = dict(pump_module.__dict__)
    exec(compile(source.replace(guard, "", 1), "<omit-delivered-nonfinite-normalization>", "exec"), namespace)
    monkeypatch.setattr(PumpSimulation, "transition", namespace["transition"])

    store, sim, operation, confirm_at = _prepared(tmp_path)
    monkeypatch.setattr(app, "pump_sim", sim)
    body = {
        "event_type": "confirm", "event_id": "evt-confirm-1",
        "expected_version": operation["version"], "farm": operation["farm"],
        "plot": operation["plot"], "simulation": True,
        "simulation_confirmed": True,
        "evidence": _good_confirm_evidence(confirm_at, delivered_ml=float("nan")),
    }
    before = _snapshot(store)
    with TestClient(app.app, raise_server_exceptions=False) as client:
        response = client.post(
            f"/api/v1/pump-simulation/operations/{operation['operation_id']}/transitions",
            content=json.dumps(body), headers={"content-type": "application/json"},
        )
    assert response.status_code == 500
    assert response.json()["detail"] == "Internal pump simulation failure"
    assert _snapshot(store) == before
