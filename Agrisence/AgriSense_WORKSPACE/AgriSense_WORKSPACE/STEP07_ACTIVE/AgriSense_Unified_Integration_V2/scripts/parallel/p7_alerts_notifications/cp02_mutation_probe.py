"""Causal CP02/CP02-R1 mutation campaigns with assertion-only failures and exact restore.

This driver never commits or publishes mutations. Each campaign runs a passing
baseline, one exact source mutation whose target must fail one intended assertion
(not error), restores the original bytes and SHA-256, then reruns the same target
successfully. R1 reports are stored separately from the historical CP02 report.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "scripts/parallel/p7_alerts_notifications/cp02_lifecycle.py"
RUNNER = ROOT / "scripts/parallel/p7_alerts_notifications/run_tests.py"
DEFAULT_EVIDENCE = ROOT / "docs/M3/parallel/P7-alerts-notifications/evidence/CP02/R1/mutations"

CAMPAIGNS = (
    {
        "name": "deduplication_bypass",
        "node": "test_cp02_lifecycle.CP02LifecycleControlTests.test_C05_exact_replay_is_suppressed_without_new_event_or_audit",
        "old": '                        event_id=event_id,\n                        decision="REPLAY_SUPPRESSED",',
        "new": '                        event_id=event_id,\n                        decision="REPLAY_ADMITTED_NOT_SUPPRESSED",',
        "target_assertion": "C05 exact replay disposition and suppression contract",
    },
    {
        "name": "recovery_false_clear_bypass",
        "node": "test_cp02_lifecycle.CP02LifecycleControlTests.test_C11_missing_stale_or_mismatched_recovery_cannot_clear",
        "old": "        if not eligible:\n            return rejection, active[\"episode_id\"], None\n",
        "new": "        if False and not eligible:\n            return rejection, active[\"episode_id\"], None\n",
        "target_assertion": "C11 missing/stale/mismatched recovery leaves incident active",
    },
    {
        "name": "trusted_scope_authorization_bypass",
        "node": "test_cp02_lifecycle.CP02LifecycleControlTests.test_C13_tenant_resource_and_actor_scope_isolation_fail_closed",
        "old": (
            "    return compare_scope_claims(\n"
            "        trusted_context=simulation.scope_context,\n"
            "        claims=_claims_snapshot(caller_claims),\n"
            "    )\n"
        ),
        "new": (
            "    return ScopeMatch(\n"
            "        simulation.scope_context.identity, simulation.scope_context.context_ref\n"
            "    )\n"
        ),
        "target_assertion": "C13 foreign tenant caller claim is refused against separate synthetic scope",
    },
    {
        "name": "source_clock_ordering_bypass",
        "node": "test_cp02_r1.CP02R1FiniteCorrectionTests.test_R1_02_unrelated_clocks_are_unordered_but_valid_newer_clock_can_resolve_and_recur",
        "old": '        if previous_clock != source_clock_id:\n            return "UNORDERED_SOURCE_CLOCK_PRESERVED"\n',
        "new": '        if False and previous_clock != source_clock_id:\n            return "UNORDERED_SOURCE_CLOCK_PRESERVED"\n',
        "target_assertion": "R1-02 unrelated source clocks cannot order escalation or recovery",
    },
    {
        "name": "fixture_time_consistency_bypass",
        "node": "test_cp02_r1.CP02R1FiniteCorrectionTests.test_R1_03_fixture_time_consistency_gates_open_escalate_and_recovery",
        "old": '            elif time_consistency_status != "TIME_CONSISTENT":\n',
        "new": '            elif False and time_consistency_status != "TIME_CONSISTENT":\n',
        "target_assertion": "R1-03 future observations cannot open or alter lifecycle state",
    },
    {
        "name": "mapping_source_version_bypass",
        "node": "test_cp02_r1.CP02R1FiniteCorrectionTests.test_R1_02_mappings_bind_source_ref_version_blob_and_provenance",
        "old": '                or source.source_version != mapping.source_version\n',
        "new": '                or False and source.source_version != mapping.source_version\n',
        "target_assertion": "R1-02 fixture mappings require the pinned producer source version",
    },
    {
        "name": "consumer_incident_scope_filter_bypass",
        "node": "test_cp02_r1.CP02R1FiniteCorrectionTests.test_R1_04_consumer_reads_and_aggregates_are_isolated_between_two_tenants",
        "old": '            """SELECT * FROM incident_projection\n               WHERE incident_id=? AND episode_id=? AND scope_json=?""",',
        "new": '            """SELECT * FROM incident_projection\n               WHERE incident_id=? AND episode_id=? AND (scope_json=? OR 1=1)""",',
        "target_assertion": "R1-04 known foreign incident IDs cannot bypass the five-dimension read scope",
    },
    {
        "name": "consumer_aggregate_scope_filter_bypass",
        "node": "test_cp02_r1.CP02R1FiniteCorrectionTests.test_R1_04_consumer_reads_and_aggregates_are_isolated_between_two_tenants",
        "old": '"SELECT COUNT(*) FROM event_log WHERE scope_json=?", (scope_json,),',
        "new": '"SELECT COUNT(*) FROM event_log WHERE scope_json=? OR 1=1", (scope_json,),',
        "target_assertion": "R1-04 event aggregates remain tenant-scoped",
    },
)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _display_path(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def _junit_summary(path: Path) -> dict:
    root = ET.parse(path).getroot()
    cases = root.findall("testcase")
    return {
        "tests": int(root.attrib.get("tests", "0")),
        "failures": int(root.attrib.get("failures", "0")),
        "errors": int(root.attrib.get("errors", "0")),
        "skipped": int(root.attrib.get("skipped", "0")),
        "case_ids": [f"{case.attrib.get('classname','')}.{case.attrib.get('name','')}" for case in cases],
        "failure_types": [item.attrib.get("type", "") for case in cases for item in case.findall("failure")],
        "error_types": [item.attrib.get("type", "") for case in cases for item in case.findall("error")],
        "bytes": path.stat().st_size,
        "sha256": _sha256(path.read_bytes()),
        "path": _display_path(path),
    }


def _run_node(*, python: str, evidence: Path, campaign: str, phase: str, node: str) -> dict:
    junit = evidence / f"{campaign}-{phase}.junit.xml"
    stdout_path = evidence / f"{campaign}-{phase}.stdout.txt"
    stderr_path = evidence / f"{campaign}-{phase}.stderr.txt"
    suite_name = f"p7_alerts_notifications.cp02_mutation_{campaign}_{phase}"
    command = [
        python, str(RUNNER.relative_to(ROOT)),
        "--junit", str(junit), "--junit-suite", suite_name, "--test", node,
    ]
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    completed = subprocess.run(command, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, check=False)
    stdout_path.write_bytes(completed.stdout)
    stderr_path.write_bytes(completed.stderr)
    if not junit.is_file():
        raise RuntimeError(f"runner did not create JUnit for {campaign}/{phase}")
    return {
        "command_argv": command,
        "command_shell_display": "PYTHONDONTWRITEBYTECODE=1 " + shlex.join(command),
        "process_exit_code": completed.returncode,
        "stdout": {
            "path": _display_path(stdout_path),
            "bytes": len(completed.stdout),
            "sha256": _sha256(completed.stdout),
        },
        "stderr": {
            "path": _display_path(stderr_path),
            "bytes": len(completed.stderr),
            "sha256": _sha256(completed.stderr),
        },
        "junit": _junit_summary(junit),
    }


def _expect_pass(result: dict, name: str) -> None:
    summary = result["junit"]
    if (result["process_exit_code"] != 0 or summary["tests"] != 1
            or summary["failures"] or summary["errors"] or summary["skipped"]):
        raise RuntimeError(f"{name} did not pass exactly one node: {result}")


def _expect_intended_assertion_failure(result: dict, campaign: dict) -> None:
    summary = result["junit"]
    expected_suffix = campaign["node"].split(".")[-1]
    if (result["process_exit_code"] != 1 or summary["tests"] != 1
            or summary["failures"] != 1 or summary["errors"] != 0
            or summary["skipped"] != 0
            or summary["failure_types"] != ["AssertionError"]
            or not any(expected_suffix in case_id for case_id in summary["case_ids"])):
        raise RuntimeError(f"{campaign['name']} did not cause the intended assertion-only failure: {result}")


def run(python: str, evidence: Path) -> dict:
    evidence.mkdir(parents=True, exist_ok=True)
    original = SOURCE.read_bytes()
    original_hash = _sha256(original)
    records = []
    for campaign in CAMPAIGNS:
        current = SOURCE.read_bytes()
        if _sha256(current) != original_hash:
            raise RuntimeError("CP02 source is not restored to the initial campaign identity")
        try:
            baseline = _run_node(
                python=python, evidence=evidence, campaign=campaign["name"],
                phase="baseline", node=campaign["node"],
            )
            _expect_pass(baseline, campaign["name"] + " baseline")
            text = current.decode("utf-8", "strict")
            if text.count(campaign["old"]) != 1:
                raise RuntimeError(
                    f"{campaign['name']} mutation anchor count is {text.count(campaign['old'])}, expected exactly 1"
                )
            mutated = text.replace(campaign["old"], campaign["new"], 1).encode("utf-8")
            mutant_hash = _sha256(mutated)
            SOURCE.write_bytes(mutated)
            try:
                mutant = _run_node(
                    python=python, evidence=evidence, campaign=campaign["name"],
                    phase="mutant", node=campaign["node"],
                )
                _expect_intended_assertion_failure(mutant, campaign)
            finally:
                SOURCE.write_bytes(original)
            restored_hash = _sha256(SOURCE.read_bytes())
            if restored_hash != original_hash:
                raise RuntimeError(f"{campaign['name']} failed exact byte restoration")
            restored = _run_node(
                python=python, evidence=evidence, campaign=campaign["name"],
                phase="restored", node=campaign["node"],
            )
            _expect_pass(restored, campaign["name"] + " restored")
            records.append({
                "name": campaign["name"],
                "target_node": campaign["node"],
                "target_assertion": campaign["target_assertion"],
                "baseline": baseline,
                "mutant": mutant,
                "restored": restored,
                "source_sha256_original": original_hash,
                "source_sha256_mutant": mutant_hash,
                "source_sha256_restored": restored_hash,
                "exact_byte_restoration": SOURCE.read_bytes() == original,
                "status": "PASS",
            })
            print(f"MUTATION_PASS {campaign['name']} target={campaign['node']}")
        finally:
            if SOURCE.read_bytes() != original:
                SOURCE.write_bytes(original)
            if _sha256(SOURCE.read_bytes()) != original_hash:
                raise RuntimeError(f"{campaign['name']} source SHA-256 restoration failed")

    report = {
        "schema": "p7-cp02-r1-causal-mutation-report/1",
        "runtime_python": python,
        "runtime_version": sys.version.split()[0],
        "source_path": str(SOURCE.relative_to(ROOT)),
        "campaign_count": len(records),
        "campaigns_passed": len(records),
        "source_sha256_after_all_restores": _sha256(SOURCE.read_bytes()),
        "campaigns": records,
        "overall_status": "PASS" if len(records) == len(CAMPAIGNS) else "FAIL",
    }
    report_path = evidence / "mutation-report.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"MUTATION_REPORT={_display_path(report_path)}")
    print(f"MUTATION_CAMPAIGNS={len(records)}")
    print(f"MUTATION_PASSED={len(records)}")
    print(f"SOURCE_SHA256_RESTORED={report['source_sha256_after_all_restores']}")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", default=sys.executable, help="bounded Python executable")
    parser.add_argument("--evidence", type=Path, default=DEFAULT_EVIDENCE,
                        help="CP02 mutation evidence directory")
    args = parser.parse_args(argv)
    evidence = args.evidence if args.evidence.is_absolute() else ROOT / args.evidence
    try:
        report = run(args.python, evidence)
    except Exception as exc:
        print(f"MUTATION_DRIVER_FAILURE={type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0 if report["overall_status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
