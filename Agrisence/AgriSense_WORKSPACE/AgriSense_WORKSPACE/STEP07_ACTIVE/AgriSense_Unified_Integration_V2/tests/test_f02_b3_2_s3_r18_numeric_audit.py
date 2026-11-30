"""Negative controls for executable finite Package-A numerical acceptance."""
from pathlib import Path
import runpy
import xml.etree.ElementTree as ET

import pytest


ROOT = Path(__file__).resolve().parents[1]
AUDIT_PATH = ROOT / "docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py"
AUDIT = runpy.run_path(str(AUDIT_PATH))


def complete_group_xml(tmp_path):
    """Build a minimal synthetic report with every mandatory mapped node."""
    nodes = set()
    for group_names in AUDIT["PACKAGE_A_REQUIRED_GROUPS"].values():
        for group in group_names:
            suite, group_nodes = AUDIT["R11_CONSUMER_GROUPS"][group]
            nodes.update((suite, node) for node in group_nodes)
    root = ET.Element("testsuite")
    for suite, name in sorted(nodes):
        ET.SubElement(root, "testcase", classname=f"tests.{suite}", name=name)
    path = tmp_path / "package-a-positive.xml"
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)
    return path


def test_package_a_gate_accepts_complete_required_groups(tmp_path):
    audit = AUDIT
    xml = complete_group_xml(tmp_path)
    assert audit["package_a_numerical_issues"](xml, 0, [], []) == []

    # Clearing the finite Package-A marker cannot clear unrelated global work.
    proven = (
        "rule4_simulation_non_string_profile_key_disposition",
        "ventilation_modern_and_legacy_dynamic_profile_grammar",
    )
    unresolved = audit["unresolved_obligations"](proven, True, True)
    assert "end_to_end_numerical_domain_and_accounting_equivalence" not in unresolved
    assert "rule4_simulation_binary_rounding_can_exceed_existing_limits" not in unresolved
    assert "independent_all_nine_consumers_bidirectional_semantics_and_carriers" in unresolved
    assert "independent_all_supported_paths_and_ambiguities" in unresolved
    assert not audit["completion_status"]([], 0, unresolved)


@pytest.mark.parametrize("defect", ["missing", "failed", "skipped", "xfail", "substituted"])
def test_package_a_gate_rejects_missing_failed_skipped_xfailed_or_substituted_proof(tmp_path, defect):
    xml = complete_group_xml(tmp_path)
    root = ET.parse(xml).getroot()
    case = next(root.iter("testcase"))
    manifest_issues = []
    if defect == "missing":
        root.remove(case)
    elif defect == "failed":
        ET.SubElement(case, "failure", message="negative control")
    elif defect == "skipped":
        ET.SubElement(case, "skipped", message="negative control")
    elif defect == "xfail":
        ET.SubElement(case, "skipped", type="pytest.xfail", message="negative control")
    else:
        case.set("name", "substituted_mandatory_node")
        manifest_issues.append("mandatory suite count/hash changed")
    ET.ElementTree(root).write(xml, encoding="utf-8", xml_declaration=True)

    issues = AUDIT["package_a_numerical_issues"](xml, 0, [], manifest_issues)
    assert issues
    unresolved = AUDIT["unresolved_obligations"]((), True, False)
    assert "end_to_end_numerical_domain_and_accounting_equivalence" in unresolved


def test_package_a_gate_requires_successful_child_and_database_isolation(tmp_path):
    xml = complete_group_xml(tmp_path)
    gate = AUDIT["package_a_numerical_issues"]
    assert gate(xml, 1, [], [])
    assert gate(xml, 0, ["actual child DB path/PRAGMA mismatch"], [])
    assert gate(xml, 0, [], ["mandatory proof suite substituted or changed"])
    assert "end_to_end_numerical_domain_and_accounting_equivalence" in AUDIT["unresolved_obligations"](
        (), True, False
    )


def test_package_a_gate_rejects_missing_subcondition_mapping(tmp_path, monkeypatch):
    xml = complete_group_xml(tmp_path)
    monkeypatch.delitem(AUDIT["PACKAGE_A_REQUIRED_GROUPS"], "N3.1")
    issues = AUDIT["package_a_numerical_issues"](xml, 0, [], [])
    assert any("mapping missing or substituted" in issue for issue in issues)
    assert "end_to_end_numerical_domain_and_accounting_equivalence" in AUDIT["unresolved_obligations"](
        (), True, False
    )
