"""CP04 fail/mutate/assertion-fail/exact-restore causal campaigns."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SOURCE = HERE / "cp04_indicators.py"
TEST_SOURCE = ROOT / "tests/parallel/p7_alerts_notifications/test_cp04_indicators.py"
RUNNER = HERE / "run_tests.py"
DEFAULT_EVIDENCE = ROOT / "docs/M3/parallel/P7-alerts-notifications/evidence/CP04/qualification/mutations"

CAMPAIGNS = (
    {
        "name": "required_health_policy_binding_bypass",
        "node": "test_cp04_indicators.CP04IndicatorAndCrossLaneTests.test_15_required_health_policy_is_independent_and_optional_components_do_not_block",
        "anchor": "if (snapshot.policy_version != policy.version or snapshot.policy_id != policy.policy_id\n            or snapshot.policy_sha256 != policy.fingerprint_sha256\n            or snapshot.required_components != policy.required_components):\n        return False, \"HEALTH_REQUIRED_POLICY_BINDING_MISMATCH\"",
        "mutant": "if False:\n        return False, \"HEALTH_REQUIRED_POLICY_BINDING_MISMATCH\"",
        "assertion": "A snapshot bound to another required-health policy must not authorize GREEN_HEALTHY.",
    },
    {
        "name": "critical_fault_retention_priority_bypass",
        "node": "test_cp04_indicators.CP04IndicatorAndCrossLaneTests.test_16_critical_fault_latches_across_missing_context_and_restart_until_cp02_recovery",
        "anchor": "                if active_latches:\n                    incident_ids = tuple(sorted(set(incident_ids).union(",
        "mutant": "                if False and active_latches:\n                    incident_ids = tuple(sorted(set(incident_ids).union(",
        "assertion": "A persisted unresolved CP02 S2 latch remains RED_CRITICAL when lifecycle/outbox context disappears.",
    },
    {
        "name": "p6_capture_receipt_digest_binding_bypass",
        "node": "test_cp04_indicators.CP04IndicatorAndCrossLaneTests.test_13_p6_receipt_fixtures_are_independent_correlated_and_fault_preempted",
        "anchor": "                or receipt.bytes_sha256 != descriptor.bytes_sha256",
        "mutant": "                or False and receipt.bytes_sha256 != descriptor.bytes_sha256",
        "assertion": "A P6-local synthetic receipt fixture must correlate to the exact capture descriptor digest.",
    },
    {
        "name": "cp03_attempt_time_fence_fail_closed_bypass",
        "node": "test_cp04_indicators.CP04IndicatorAndCrossLaneTests.test_23_cp03_provider_receipt_must_match_dispatch_attempt_time_fences",
        "anchor": "            if outbox_corrupt and base_state not in {",
        "mutant": "            if False and outbox_corrupt and base_state not in {",
        "assertion": "A CP03 attempt/result time-fence violation is surfaced as RED_UNAVAILABLE rather than a healthy projection.",
    },
    {
        "name": "monotonic_clock_regression_latch_bypass",
        "node": "test_cp04_indicators.CP04IndicatorAndCrossLaneTests.test_21_backward_time_on_restart_latches_projection_unavailable",
        "anchor": "            if parsed < high_water:",
        "mutant": "            if False and parsed < high_water:",
        "assertion": "A reopened CP04 store must reject a clock earlier than its durable high-water mark.",
    },
    {
        "name": "audible_mute_expiry_bypass",
        "node": "test_cp04_indicators.CP04IndicatorAndCrossLaneTests.test_04_audible_mute_is_separately_authorized_expiring_and_buzzer_only",
        "anchor": "        active = issued <= now < until",
        "mutant": "        active = issued <= now",
        "assertion": "Mute expires at the exact finite deadline and cannot suppress the critical audible intent afterward.",
    },
    {
        "name": "critical_suppressed_receipt_replay_rearm_bypass",
        "node": "test_cp04_indicators.CP04IndicatorAndCrossLaneTests.test_19_receipt_consumed_while_critical_cannot_rearm_yellow_on_replay",
        "anchor": "                        # Exact durable replay is idempotent. A receipt previously\n                        # consumed or suppressed by a red state cannot re-arm yellow.\n                        continue",
        "mutant": "                        # Mutant: exact durable replay re-arms a suppressed notice.\n                        if current_notice is None:\n                            current_notice = {\"notice_token\": candidate[\"notice_token\"],\n                                             \"observed_at\": candidate[\"observed_at\"],\n                                             \"expires_at\": candidate[\"expires_at\"]}\n                        continue",
        "assertion": "A receipt consumed while RED_CRITICAL cannot re-arm YELLOW_NOTICE on exact replay after recovery.",
    },
    {
        "name": "upload_attempt_receipt_eligibility_bypass",
        "node": "test_cp04_indicators.CP04IndicatorAndCrossLaneTests.test_36_upload_attempt_control_e_only_handed_off_or_indeterminate_is_receipt_eligible",
        "anchor": "        if attempt.outcome not in _CP04_RECEIPT_ELIGIBLE_ATTEMPT_OUTCOMES:\n",
        "mutant": "        if False:  # mutant accepts every retained proposal outcome\n",
        "assertion": "A separate synthetic receipt cannot be admitted from RESERVED, POSSIBLY_HANDED_OFF, or definite-refusal attempt history.",
    },
    {
        "name": "trusted_scope_node_authorization_bypass",
        "node": "test_cp04_indicators.CP04IndicatorAndCrossLaneTests.test_40_audible_mute_refuses_untrusted_scope_and_foreign_node",
        "anchor": "        if node_id != identity.device_id:\n            raise MuteRefused(\"audible-mute target is unavailable in this scope\")",
        "mutant": "        if False and node_id != identity.device_id:\n            raise MuteRefused(\"audible-mute target is unavailable in this scope\")",
        "assertion": "Only the trusted five-field scope and its authorized node may receive audible mute; a foreign-node target is refused.",
        "mutant_failure_signature": "MuteRefused not raised",
    },
    {
        "name": "audible_mute_red_resolution_separation_bypass",
        "node": "test_cp04_indicators.CP04IndicatorAndCrossLaneTests.test_04_audible_mute_is_separately_authorized_expiring_and_buzzer_only",
        "anchor": "        return state, state == \"RED_CRITICAL\" and not mute_active",
        "mutant": "        return (\"GREEN_HEALTHY\" if mute_active else state), state == \"RED_CRITICAL\" and not mute_active",
        "assertion": "Mute suppresses only buzzer intent: the projected state stays RED_CRITICAL, while the separate same-episode CP02 status read remains ACTIVE.",
        "mutant_failure_signature": "'GREEN_HEALTHY' != 'RED_CRITICAL'",
    },
)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _junit_summary(path: Path) -> dict:
    root = ET.parse(path).getroot()
    cases = root.findall("testcase")
    return {
        "tests": int(root.attrib.get("tests", "0")),
        "failures": int(root.attrib.get("failures", "0")),
        "errors": int(root.attrib.get("errors", "0")),
        "skipped": int(root.attrib.get("skipped", "0")),
        "failure_types": [node.attrib.get("type", "") for case in cases for node in case.findall("failure")],
        "failure_messages": [node.attrib.get("message", "") for case in cases for node in case.findall("failure")],
        "error_types": [node.attrib.get("type", "") for case in cases for node in case.findall("error")],
        "case_names": [case.attrib.get("name", "") for case in cases],
        "bytes": path.stat().st_size,
        "sha256": _sha256(path.read_bytes()),
    }


def _run_node(*, python: str, evidence: Path, campaign: dict, phase: str) -> dict:
    junit = evidence / f"{campaign['name']}-{phase}.junit.xml"
    stdout_path = evidence / f"{campaign['name']}-{phase}.stdout.txt"
    stderr_path = evidence / f"{campaign['name']}-{phase}.stderr.txt"
    command = [
        python, str(RUNNER.relative_to(ROOT)), "--junit", str(junit),
        "--junit-suite", f"p7_alerts_notifications.cp04_mutation_{campaign['name']}_{phase}",
        "--test", campaign["node"],
    ]
    environment = os.environ.copy()
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    started = time.monotonic()
    completed = subprocess.run(
        command, cwd=ROOT, env=environment,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    elapsed_seconds = time.monotonic() - started
    stdout_path.write_bytes(completed.stdout)
    stderr_path.write_bytes(completed.stderr)
    if not junit.is_file():
        raise RuntimeError(f"{campaign['name']}/{phase}: test runner did not write JUnit")
    return {
        "command_argv": command,
        "command_shell_display": "PYTHONDONTWRITEBYTECODE=1 " + shlex.join(command),
        "process_exit_code": completed.returncode,
        "runtime_seconds": round(elapsed_seconds, 6),
        "stdout": {"path": str(stdout_path.relative_to(ROOT)),
                   "bytes": len(completed.stdout), "sha256": _sha256(completed.stdout)},
        "stderr": {"path": str(stderr_path.relative_to(ROOT)),
                   "bytes": len(completed.stderr), "sha256": _sha256(completed.stderr)},
        "junit": _junit_summary(junit),
    }


def _expect_pass(result: dict, label: str) -> None:
    summary = result["junit"]
    if (result["process_exit_code"] != 0 or summary["tests"] != 1
            or summary["failures"] != 0 or summary["errors"] != 0 or summary["skipped"] != 0):
        raise RuntimeError(f"{label} did not pass exactly one target test: {result}")


def _expect_assertion_failure(result: dict, campaign: dict) -> None:
    summary = result["junit"]
    target_name = campaign["node"].split(".")[-1]
    if (result["process_exit_code"] != 1 or summary["tests"] != 1
            or summary["failures"] != 1 or summary["errors"] != 0 or summary["skipped"] != 0
            or summary["failure_types"] != ["AssertionError"]
            or summary["error_types"]
            or len(summary["failure_messages"]) != 1
            or (campaign.get("mutant_failure_signature") is not None
                and campaign["mutant_failure_signature"] not in summary["failure_messages"][0])
            or not any(target_name in item for item in summary["case_names"])):
        raise RuntimeError(f"{campaign['name']} did not cause one intended assertion-only failure: {result}")


def run(python: str, evidence: Path, campaign_names: list[str] | None = None) -> dict:
    evidence.mkdir(parents=True, exist_ok=True)
    if (not SOURCE.resolve().is_relative_to(ROOT.resolve())
            or not TEST_SOURCE.resolve().is_relative_to(ROOT.resolve())):
        raise RuntimeError("CP04 mutation subject escaped the active repository root")
    test_original = TEST_SOURCE.read_bytes()
    test_source_sha = _sha256(test_original)
    if campaign_names is None:
        selected = CAMPAIGNS
    else:
        requested = set(campaign_names)
        known = {campaign["name"] for campaign in CAMPAIGNS}
        if not requested or requested.difference(known) or len(requested) != len(campaign_names):
            raise RuntimeError(f"invalid or repeated campaign selection: {campaign_names}")
        selected = tuple(campaign for campaign in CAMPAIGNS if campaign["name"] in requested)
    original = SOURCE.read_bytes()
    original_sha = _sha256(original)
    original_text = original.decode("utf-8", "strict")
    records = []
    for campaign in selected:
        if SOURCE.read_bytes() != original:
            raise RuntimeError("CP04 source was not exactly restored before a campaign")
        if TEST_SOURCE.read_bytes() != test_original:
            raise RuntimeError("CP04 test source changed during the mutation campaigns")
        if original_text.count(campaign["anchor"]) != 1:
            raise RuntimeError(
                f"{campaign['name']}: mutation anchor count is "
                f"{original_text.count(campaign['anchor'])}, expected one"
            )
        baseline = _run_node(python=python, evidence=evidence, campaign=campaign, phase="baseline")
        _expect_pass(baseline, campaign["name"] + " baseline")
        mutant = original_text.replace(campaign["anchor"], campaign["mutant"], 1).encode("utf-8")
        if mutant == original:
            raise RuntimeError(f"{campaign['name']}: mutation made no byte change")
        mutant_sha = _sha256(mutant)
        mutant_result = None
        restore_sha = None
        try:
            SOURCE.write_bytes(mutant)
            if SOURCE.read_bytes() != mutant or _sha256(SOURCE.read_bytes()) != mutant_sha:
                raise RuntimeError(f"{campaign['name']}: mutant bytes failed readback")
            mutant_result = _run_node(python=python, evidence=evidence, campaign=campaign, phase="mutant")
            _expect_assertion_failure(mutant_result, campaign)
        finally:
            SOURCE.write_bytes(original)
            restored_bytes = SOURCE.read_bytes()
            restore_sha = _sha256(restored_bytes)
            if restored_bytes != original or restore_sha != original_sha:
                raise RuntimeError(f"{campaign['name']}: source bytes did not restore exactly")
        restored_result = _run_node(python=python, evidence=evidence, campaign=campaign, phase="restored")
        _expect_pass(restored_result, campaign["name"] + " restored")
        if TEST_SOURCE.read_bytes() != test_original:
            raise RuntimeError("CP04 test source bytes changed during a mutation campaign")
        records.append({
            "name": campaign["name"],
            "target_node": campaign["node"],
            "intended_assertion": campaign["assertion"],
            "mutant_failure_signature": campaign.get("mutant_failure_signature"),
            "test_source_sha256": test_source_sha,
            "anchor": campaign["anchor"],
            "replacement": campaign["mutant"],
            "original_source_sha256": original_sha,
            "mutant_source_sha256": mutant_sha,
            "restored_source_sha256": restore_sha,
            "baseline": baseline,
            "mutant": mutant_result,
            "restored": restored_result,
            "status": "PASS_CAUSAL_ASSERTION_ONLY_AND_EXACT_RESTORE",
        })

    report = {
        "schema": "p7-cp04-causal-mutation-report/1",
        "runtime_python_executable": python,
        "runtime_python_version": sys.version.split()[0],
        "source_path": str(SOURCE.relative_to(ROOT)),
        "source_sha256_after_all_restores": _sha256(SOURCE.read_bytes()),
        "test_source_path": str(TEST_SOURCE.relative_to(ROOT)),
        "test_source_sha256": _sha256(TEST_SOURCE.read_bytes()),
        "campaign_count": len(records),
        "campaigns_passed": len(records),
        "campaign_selection": [item["name"] for item in selected],
        "campaigns_available": len(CAMPAIGNS),
        "campaigns": records,
        "overall_status": "PASS" if len(records) == len(selected) else "FAIL",
    }
    report_path = evidence / "mutation-report.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"CP04_MUTATION_REPORT={report_path.relative_to(ROOT)}")
    print(f"CP04_MUTATION_CAMPAIGNS={len(records)}")
    print(f"CP04_MUTATION_PASSED={sum(item['status'].startswith('PASS') for item in records)}")
    print(f"CP04_SOURCE_SHA256_RESTORED={report['source_sha256_after_all_restores']}")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", default=sys.executable,
                        help="verified private bounded qualification interpreter")
    parser.add_argument("--evidence", type=Path, default=DEFAULT_EVIDENCE,
                        help="CP04 mutation evidence directory under the active docs tree")
    parser.add_argument("--campaign", action="append", dest="campaigns",
                        help="run only this named campaign; repeat for a finite selection")
    args = parser.parse_args(argv)
    evidence = args.evidence if args.evidence.is_absolute() else ROOT / args.evidence
    try:
        report = run(args.python, evidence, args.campaigns)
    except Exception as exc:
        print(f"CP04_MUTATION_DRIVER_FAILURE={type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0 if report["overall_status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
