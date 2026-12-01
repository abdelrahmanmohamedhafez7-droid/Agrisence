"""R24 D05: bounded actual vent-lifecycle override-duration proof.

The exact path is the required scalar ``duration_s`` on
``VentSimulation.activate_override``. Tests exercise the actual provisional
limit, persisted/derived expiry, scoped A/B/group lifecycle boundaries and
original typed-evidence guard. This does not authorize physical movement or
close the whole lifecycle consumer or S3 global obligations.
"""
from __future__ import annotations

import copy
import inspect
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest


CONSUMER = "vent_lifecycle"
PATH = "duration_s"
PATTERN = r"^duration_s$"
FEATURE = "s3.vent_lifecycle_duration_s"
CATEGORY = "safety_configuration"
FAMILY = "vent_lifecycle_override_duration"
ENTRY_POINT = "services.vent_simulation.VentSimulation.activate_override"
SOURCE_SCOPE = "declared simulation context, scoped persisted override or operation and its method-specific replay"
AUTHORITY = "software-only override or failure audit; operator declarations are not authentication and no physical actuation is authorized"
SUITE = "test_f02_b3_2_s3_r24_d05"
GROUP = "d05_vent_lifecycle_override_duration"
MAX_DURATION_S = 3600.0
NOW = datetime(2026, 11, 23, 12, 0, 0, tzinfo=timezone.utc)
FARM = "d05farm"
PLOT = "d05plot"

EXPECTED = {
    "feature": FEATURE,
    "category": CATEGORY,
    "contract_family": FAMILY,
    "representation": "finite nonboolean number",
    "quantity": "duration",
    "unit": "s",
    "applicability": "activate_override only",
    "validation": "positive duration at most configured provisional simulation maximum; creates expiry timestamp",
    "missing_behavior": "missing, boolean, nonfinite, nonpositive or above maximum rejects",
    "entry_point": ENTRY_POINT,
    "source_method_profile_time_quality_scope": SOURCE_SCOPE,
    "authority_restriction": AUTHORITY,
    "disposition": "PARTIAL_PENDING_INDEPENDENT_REVIEW",
}

NODE_NAMES = (
    "test_d05_independent_actual_duration_contract_oracle",
    "test_d05_audit_gate_requires_exact_nodes_and_non_skipped_cases",
    "test_d05_contract_oracle_rejects_method_mapping_and_metadata_mutations",
    "test_d05_method_scope_and_duration_path_intersections_are_exact",
    "test_d05_missing_duration_is_a_required_method_argument",
    "test_d05_actual_duration_domain_is_bounded_and_checked_before_database",
    "test_d05_unrepresentable_integer_duration_is_a_controlled_rejection",
    "test_d05_expiry_boundary_is_exact_and_preserves_activation_history",
    "test_d05_a_b_group_identity_and_legacy_noncoverage_remain_separate",
    "test_d05_all_typed_evidence_rejected_at_duration_before_database",
    "test_d05_nested_typed_evidence_rejected_without_scalar_alias_promotion",
)


def check_d05_oracle(matrix: dict) -> bool:
    """Independent exact-path, method-specific, finite-slice oracle."""
    from preprocessing.feature_compatibility import _consumer_feature
    from services.vent_contracts import VENT_OVERRIDE_MAX_DURATION_S
    from services.vent_simulation import VentSimulation

    rows = [row for row in matrix["s3_contract_coverage"]
            if row["consumer"] == CONSUMER]
    aliases = [item for item in matrix["path_aliases"]
               if item["consumer"] == CONSUMER]
    row_hits = [row for row in rows if re.fullmatch(row["path_pattern"], PATH)]
    alias_hits = [item for item in aliases if re.fullmatch(item["pattern"], PATH)]
    assert len(row_hits) == len(alias_hits) == 1
    row, alias = row_hits[0], alias_hits[0]
    assert row["path_pattern"] == PATTERN
    assert alias["pattern"] == PATTERN
    for key, expected in EXPECTED.items():
        assert row.get(key) == expected, (key, row.get(key), expected)
    assert row["actual_entry_points"] == [ENTRY_POINT]
    assert alias["feature"] == FEATURE
    assert _consumer_feature(CONSUMER, PATH) == FEATURE
    assert VENT_OVERRIDE_MAX_DURATION_S == MAX_DURATION_S

    # The field belongs to activation, not state initialization, automatic
    # create, release, or any transition method. This is the method-specific
    # intersection, rather than a global claim about similarly named fields.
    lifecycle_methods = (
        "activate_override", "release_override", "initialize_state",
        "create_operation", "acknowledge_operation", "start_operation",
        "mark_result_pending", "confirm_result", "fail_operation",
        "cancel_operation",
    )
    actual_methods = tuple(
        name for name in lifecycle_methods
        if PATH in inspect.signature(getattr(VentSimulation, name)).parameters
    )
    assert actual_methods == ("activate_override",)

    # Exact reverse checks for this concrete field, never an inferred global
    # reverse-map property.
    assert [(item["path_pattern"], item["feature"]) for item in rows
            if item["feature"] == FEATURE] == [(PATTERN, FEATURE)]
    assert [(item["pattern"], item["feature"]) for item in aliases
            if item["feature"] == FEATURE] == [(PATTERN, FEATURE)]

    contract = matrix["contracts"][FEATURE]
    assert contract["category"] == CATEGORY
    assert contract["quantity"] == "duration" and contract["unit"] == "s"
    assert contract["input_type"] == "finite scalar or typed evidence for assessment only"
    assert contract["shape"] == "scalar unless specified by consuming path"
    assert contract["method"] == "not established"
    assert contract["source"] == "declared or simulated; not verified physical evidence"
    assert contract["missing_incompatible"] == "consumer-specific missing/insufficient or rejected; no imputation"
    assert contract["execution_restriction"] == (
        "typed B3.1 evidence unavailable for execution; physical authority false"
    )
    assert contract["compatibility_role"] == "non_measurement"

    references = set(row["test"].split("; "))
    assert "tests/test_f02_b3_2_s3_r6.py::test_vent_lifecycle_action_oracle" in references
    assert "tests/test_m3_e_vent_override_lifecycle.py" in references
    assert "tests/test_m3_e_vent_simulation.py" in references
    for node in NODE_NAMES:
        assert f"tests/test_f02_b3_2_s3_r24_d05.py::{node}" in references
    return True


def test_d05_independent_actual_duration_contract_oracle():
    from preprocessing.feature_compatibility import _feature_matrix

    assert check_d05_oracle(_feature_matrix())


def test_d05_audit_gate_requires_exact_nodes_and_non_skipped_cases(tmp_path):
    import runpy

    root = Path(__file__).resolve().parents[1]
    audit = runpy.run_path(str(root / "docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py"))
    suite, nodes = audit["R11_CONSUMER_GROUPS"][GROUP]
    assert suite == SUITE
    assert nodes == NODE_NAMES
    assert audit["PROOF_MANIFEST"][suite] == (
        56, "11420294fe525e8674fa78ce67cb2cb45c81281b6ecf2f3d5fef54c6c80100e9"
    )
    assert "tests/test_f02_b3_2_s3_r24_d05.py" in audit["EXTRA_PROOF_TESTS"]
    assert GROUP in audit["R11_REQUIRED_PROOF_GROUPS"]
    spec = {GROUP: (suite, nodes)}
    result = tmp_path / "d05-audit-gate.xml"

    def write(omit=None, skipped=None):
        cases = []
        for node in nodes:
            if node == omit:
                continue
            state = "<skipped/>" if node == skipped else ""
            cases.append(f'<testcase classname="tests.{suite}" name="{node}">{state}</testcase>')
        result.write_text(
            "<testsuites><testsuite>" + "".join(cases) + "</testsuite></testsuites>",
            encoding="utf-8",
        )

    write()
    assert audit["r10_consumer_group_issues"](result, spec, required=(GROUP,)) == []
    write(omit=nodes[-1])
    assert any(f"missing {nodes[-1]}" in issue
               for issue in audit["r10_consumer_group_issues"](result, spec, required=(GROUP,)))
    write(skipped=nodes[-1])
    assert any(f"{nodes[-1]} skipped" in issue
               for issue in audit["r10_consumer_group_issues"](result, spec, required=(GROUP,)))


@pytest.mark.parametrize(
    "mutation",
    (
        "row_removed", "row_duplicated", "row_pattern", "feature", "category",
        "family", "representation", "quantity", "unit", "applicability",
        "validation", "missing_behavior", "entry_point", "actual_entry_points",
        "source_scope", "authority", "disposition", "contract_category",
        "contract_quantity", "contract_unit", "contract_input_type",
        "contract_role", "contract_execution_restriction", "alias_removed",
        "alias_pattern", "alias_feature", "alias_competing",
    ),
)
def test_d05_contract_oracle_rejects_method_mapping_and_metadata_mutations(mutation):
    from preprocessing.feature_compatibility import _feature_matrix

    matrix = copy.deepcopy(_feature_matrix())
    row = next(item for item in matrix["s3_contract_coverage"]
               if item["consumer"] == CONSUMER and item["path_pattern"] == PATTERN)
    alias = next(item for item in matrix["path_aliases"]
                 if item["consumer"] == CONSUMER and item["pattern"] == PATTERN)
    if mutation == "row_removed":
        matrix["s3_contract_coverage"].remove(row)
    elif mutation == "row_duplicated":
        matrix["s3_contract_coverage"].append(copy.deepcopy(row))
    elif mutation == "row_pattern":
        row["path_pattern"] = r"^override_duration$"
    elif mutation == "feature":
        row["feature"] = "s3.vent_lifecycle_override_id"
    elif mutation == "actual_entry_points":
        row["actual_entry_points"].append(
            "services.vent_simulation.VentSimulation.release_override"
        )
    elif mutation == "source_scope":
        row["source_method_profile_time_quality_scope"] = "changed scope"
    elif mutation == "authority":
        row["authority_restriction"] = "physical actuation allowed"
    elif mutation == "contract_category":
        matrix["contracts"][FEATURE]["category"] = "measurement"
    elif mutation == "contract_quantity":
        matrix["contracts"][FEATURE]["quantity"] = None
    elif mutation == "contract_unit":
        matrix["contracts"][FEATURE]["unit"] = "min"
    elif mutation == "contract_input_type":
        matrix["contracts"][FEATURE]["input_type"] = "arbitrary authority"
    elif mutation == "contract_role":
        matrix["contracts"][FEATURE]["compatibility_role"] = "measurement"
    elif mutation == "contract_execution_restriction":
        matrix["contracts"][FEATURE]["execution_restriction"] = "actuation enabled"
    elif mutation == "alias_removed":
        matrix["path_aliases"].remove(alias)
    elif mutation == "alias_pattern":
        alias["pattern"] = r"^duration_s.*$"
    elif mutation == "alias_feature":
        alias["feature"] = "s3.vent_lifecycle_override_id"
    elif mutation == "alias_competing":
        matrix["path_aliases"].append(
            {**alias, "feature": "s3.vent_lifecycle_override_id"}
        )
    elif mutation in (
        "category", "family", "representation", "quantity", "unit",
        "applicability", "validation", "missing_behavior", "entry_point",
        "disposition",
    ):
        key = "contract_family" if mutation == "family" else mutation
        row[key] = "mutated D05 metadata"

    with pytest.raises(AssertionError):
        check_d05_oracle(matrix)


def test_d05_method_scope_and_duration_path_intersections_are_exact():
    from preprocessing.feature_compatibility import _consumer_feature, _feature_matrix
    from services.vent_simulation import VentSimulation

    matrix = _feature_matrix()
    all_consumers = {item["consumer"] for item in matrix["path_aliases"]}
    textual_matches = [
        (item["consumer"], item["pattern"], item["feature"])
        for item in matrix["path_aliases"]
        if re.compile(item["pattern"]).search(PATH)
    ]
    assert textual_matches == [(CONSUMER, PATTERN, FEATURE)]
    assert CONSUMER in all_consumers
    assert _consumer_feature(CONSUMER, PATH) == FEATURE
    assert _consumer_feature(CONSUMER, "duration_s.extra") == "vent_lifecycle.unmapped_input"

    activate = inspect.signature(VentSimulation.activate_override).parameters
    assert activate[PATH].default is inspect.Parameter.empty


def _db(tmp_path, name="d05.sqlite3"):
    from services.persistence import GreenhouseStore

    return GreenhouseStore(tmp_path / name)


def _activation_kwargs(*, window="a", duration_s=1.0, event_id="d05-activate",
                       now=NOW, farm=FARM, plot=PLOT):
    return {
        "farm": farm,
        "plot": plot,
        "window": window,
        "requested_position": "open",
        "operator": "simulation-operator",
        "reason": "bounded D05 lifecycle test",
        "duration_s": duration_s,
        "event_id": event_id,
        "now": now,
        "simulation": True,
        "simulation_confirmed": True,
    }


def _activate(sim, **kwargs):
    values = _activation_kwargs()
    values.update(kwargs)
    return sim.activate_override(**values)


def _initialize(sim, *, window, event_id, now=NOW, farm=FARM, plot=PLOT):
    return sim.initialize_state(
        farm, plot, window=window, state="closed", quality="ok",
        initialization_evidence={"provenance": "synthetic_fixture", "synthetic": True},
        event_id=event_id, simulation=True, simulation_confirmed=True, now=now,
    )


def _count(store, table):
    with store._connect() as conn:
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def _deny_connect(*_args, **_kwargs):
    pytest.fail("duration evidence/domain guard must run before database access")


def test_d05_missing_duration_is_a_required_method_argument(monkeypatch, tmp_path):
    from services.persistence import GreenhouseStore
    from services.vent_simulation import VentSimulation

    store = _db(tmp_path)
    sim = VentSimulation(store)
    monkeypatch.setattr(store, "_connect", _deny_connect)
    kwargs = _activation_kwargs()
    kwargs.pop("duration_s")
    with pytest.raises(TypeError, match="duration_s"):
        sim.activate_override(**kwargs)


@pytest.mark.parametrize(
    "duration_s",
    (
        None, True, False, 0, -1, -0.01, float("nan"), float("inf"),
        float("-inf"), MAX_DURATION_S + 0.000001, "1", Decimal("1"),
    ),
)
def test_d05_actual_duration_domain_is_bounded_and_checked_before_database(
    duration_s, monkeypatch, tmp_path
):
    from services.vent_contracts import VentContractError, validate_override_duration
    from services.persistence import GreenhouseStore
    from services.vent_simulation import VentSimulation, VentSimulationError

    with pytest.raises((VentContractError, TypeError, ValueError)):
        validate_override_duration(duration_s)
    store = _db(tmp_path)
    sim = VentSimulation(store)
    monkeypatch.setattr(store, "_connect", _deny_connect)
    with pytest.raises(VentSimulationError):
        _activate(sim, duration_s=duration_s)


def test_d05_unrepresentable_integer_duration_is_a_controlled_rejection(monkeypatch, tmp_path):
    from services.vent_contracts import VentContractError, validate_override_duration
    from services.persistence import GreenhouseStore
    from services.vent_simulation import VentSimulation, VentSimulationError

    huge = 10 ** 10000
    with pytest.raises(VentContractError, match="finite number"):
        validate_override_duration(huge)
    store = _db(tmp_path)
    sim = VentSimulation(store)
    monkeypatch.setattr(store, "_connect", _deny_connect)
    with pytest.raises(VentSimulationError, match="finite number"):
        _activate(sim, duration_s=huge)


def test_d05_expiry_boundary_is_exact_and_preserves_activation_history(tmp_path):
    from services.persistence import GreenhouseStore
    from services.vent_simulation import VentSimulation

    store = _db(tmp_path)
    sim = VentSimulation(store)
    first = _activate(sim, event_id="d05-expiry-first", duration_s=0.25)
    assert first["duplicate"] is False
    assert first["duration_s"] == 0.25
    assert first["expires_at"] == (NOW + timedelta(microseconds=250000)).isoformat()
    assert first["control_enabled"] is False
    assert first["hardware_actuated"] is False

    expires = NOW + timedelta(microseconds=250000)
    assert sim.get_override(first["override_id"], now=expires - timedelta(microseconds=1))["status"] == "active"
    assert sim.get_override(first["override_id"], now=expires)["status"] == "expired"
    with store._connect() as conn:
        stored = conn.execute(
            "SELECT status, duration_s, expires_at FROM vent_overrides WHERE override_id=?",
            (first["override_id"],),
        ).fetchone()
    assert stored["status"] == "active"  # expiry is derived; historical row is not rewritten
    assert stored["duration_s"] == 0.25
    assert stored["expires_at"] == first["expires_at"]
    assert _count(store, "vent_override_events") == 1

    # At the inclusive expiry boundary, the old override no longer blocks a
    # fresh activation; original event/payload remains untouched.
    second = _activate(sim, event_id="d05-expiry-second", duration_s=1.0, now=expires)
    assert second["duplicate"] is False
    assert second["override_id"] != first["override_id"]
    assert sim.get_override(first["override_id"], now=expires)["expires_at"] == first["expires_at"]

    maximum = _activate(
        sim, event_id="d05-maximum", window="b", duration_s=MAX_DURATION_S
    )
    assert maximum["duration_s"] == MAX_DURATION_S
    assert maximum["expires_at"] == (NOW + timedelta(seconds=MAX_DURATION_S)).isoformat()
    assert maximum["control_enabled"] is False
    assert maximum["hardware_actuated"] is False
    assert _count(store, "vent_override_events") == 3
    assert _count(store, "vent_simulation_operations") == 0


def test_d05_a_b_group_identity_and_legacy_noncoverage_remain_separate(tmp_path):
    from services.vent_simulation import VentSimulation

    store = _db(tmp_path)
    sim = VentSimulation(store)
    _initialize(sim, window="a", event_id="d05-init-a")
    _initialize(sim, window="b", event_id="d05-init-b")
    _initialize(sim, window="legacy", event_id="d05-init-legacy")

    act_a = _activate(sim, event_id="d05-window-a", window="a", duration_s=2.0)
    act_b = _activate(sim, event_id="d05-window-b", window="b", duration_s=3.0)
    assert act_a["override_id"] != act_b["override_id"]
    assert (act_a["farm"], act_a["plot"], act_a["scope"]) == (FARM, PLOT, "a")
    assert (act_b["farm"], act_b["plot"], act_b["scope"]) == (FARM, PLOT, "b")
    assert act_a["duration_s"] == 2.0 and act_b["duration_s"] == 3.0
    assert sim.project_state(FARM, PLOT, window="a", now=NOW)["manual_override"]["override_id"] == act_a["override_id"]
    assert sim.project_state(FARM, PLOT, window="b", now=NOW)["manual_override"]["override_id"] == act_b["override_id"]

    after_b_expiry = NOW + timedelta(seconds=3)
    assert sim.get_override(act_a["override_id"], now=after_b_expiry)["status"] == "expired"
    assert sim.get_override(act_b["override_id"], now=after_b_expiry)["status"] == "expired"
    group = _activate(
        sim, event_id="d05-group", window="group", duration_s=4.0,
        now=after_b_expiry,
    )
    assert group["scope"] == "group"
    group_view = sim.project_state(FARM, PLOT, now=after_b_expiry)
    assert group_view["group"] is True
    assert group_view["manual_override"]["a"]["override_id"] == group["override_id"]
    assert group_view["manual_override"]["b"]["override_id"] == group["override_id"]
    legacy = sim.project_state(FARM, PLOT, window="legacy", now=NOW)
    assert legacy["manual_override"] is None
    assert legacy["reported_state"] == "closed"
    assert _count(store, "vent_simulation_operations") == 0
    assert all(row["hardware_actuated"] is False for row in sim.list_overrides(farm=FARM, plot=PLOT, now=after_b_expiry))


def _typed_evidence_values():
    from iot.f02_measurement_context import SimulationEvidence
    from iot.f02_registry import _scope_key
    from iot.sensor_math_reference import (
        DailyIntegral,
        ProfileIdentity,
        Quantity,
        SourceEvidence,
        source_result,
    )

    profile = ProfileIdentity("d05-test-profile", "1", "c" * 64)
    source = SourceEvidence(
        "simulation", "node", "channel", _scope_key(FARM, PLOT), "BME280",
        "air_temperature", "driver_compensated", 23.0, "°C", "decoded", "ok", NOW, profile,
    )
    result = source_result(source)
    quantity = Quantity(
        "air_temperature", 23.0, "°C", "decoded", "synthetic_fixture", observed_at=NOW,
    )
    integral_source = SourceEvidence(
        "simulation", "node", "channel", _scope_key(FARM, PLOT), "fixture",
        "dli", "synthetic_fixture", 4.0, "mol/m²", "decoded", "ok", NOW, profile,
    )
    integral_result = source_result(integral_source)
    daily = DailyIntegral(
        integral_result, NOW, NOW + timedelta(days=1), 4.0, 86400.0,
        4.0 / 86400.0, 1, False, False,
    )
    simulation = SimulationEvidence(
        "simulation", (), result, profile, "d" * 64, "unverified_claim",
        True, True, True, True,
    )
    return {
        "SourceEvidence": source,
        "Quantity": quantity,
        "MeasurementResult": result,
        "SimulationEvidence": simulation,
        "DailyIntegral": daily,
    }


@pytest.mark.parametrize(
    "carrier",
    ("SourceEvidence", "Quantity", "MeasurementResult", "SimulationEvidence", "DailyIntegral"),
)
def test_d05_all_typed_evidence_rejected_at_duration_before_database(
    carrier, monkeypatch, tmp_path
):
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from services.persistence import GreenhouseStore
    from services.vent_simulation import VentSimulation

    evidence = _typed_evidence_values()[carrier]
    store = _db(tmp_path)
    sim = VentSimulation(store)
    monkeypatch.setattr(store, "_connect", _deny_connect)
    with pytest.raises(EvidenceNotEligible) as exc:
        _activate(sim, duration_s=evidence)
    assert exc.value.path == PATH
    assert exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature == FEATURE
    assert exc.value.decision.outcome == "unavailable"
    assert not exc.value.decision.actuator_authorized


@pytest.mark.parametrize("carrier", ("dict", "list", "tuple", "Reading", "Result"))
def test_d05_nested_typed_evidence_rejected_without_scalar_alias_promotion(
    carrier, monkeypatch, tmp_path
):
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from rules.common import Reading, Result
    from services.persistence import GreenhouseStore
    from services.vent_simulation import VentSimulation

    evidence = _typed_evidence_values()["MeasurementResult"]
    values = {
        "dict": {"probe": evidence},
        "list": [evidence],
        "tuple": (evidence,),
        "Reading": Reading(evidence, "s"),
        "Result": Result("fixture", "ok", details={"probe": evidence}),
    }
    store = _db(tmp_path)
    sim = VentSimulation(store)
    monkeypatch.setattr(store, "_connect", _deny_connect)
    with pytest.raises(EvidenceNotEligible) as exc:
        _activate(sim, duration_s=values[carrier])
    expected_path = {
        "dict": "duration_s.probe",
        "list": "duration_s[0]",
        "tuple": "duration_s[0]",
        "Reading": "duration_s.value",
        "Result": "duration_s.details.probe",
    }
    assert exc.value.path == expected_path[carrier]
    assert exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature == "vent_lifecycle.unmapped_input"
    assert exc.value.decision.outcome == "unavailable"
    assert not exc.value.decision.actuator_authorized
