"""CP03 and CP03-R1 causal mutation campaigns with pass/mutate/fail/restore verification."""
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

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SOURCE = HERE / "cp03_outbox.py"
RUNNER = HERE / "run_tests.py"
DEFAULT_EVIDENCE = ROOT / "docs/M3/parallel/P7-alerts-notifications/evidence/CP03/R1/mutations"

CAMPAIGNS = (
    {
        "name": "five_dimension_scope_comparison_bypass",
        "node": "test_cp03_outbox.CP03OutboxControlTests.test_C03_all_five_scope_claims_are_compared_and_reads_are_partitioned",
        "anchor": "match = compare_scope_claims(trusted_context=trusted_scope, claims=caller_scope_claims)",
        "mutant": "match = compare_scope_claims(trusted_context=trusted_scope, claims=_scope_dict(trusted_scope.identity))",
        "assertion": "C03 each caller claim dimension must match separately trusted scope",
    },
    {
        "name": "recipient_authorization_bypass",
        "node": "test_cp03_outbox.CP03OutboxControlTests.test_C07_unregistered_authorization_cannot_create_deliverable_notifications",
        "anchor": "return any(\"receive_notification\" in json.loads(row[\"permissions_json\"]) for row in rows)",
        "mutant": "return True",
        "assertion": "C07 an ungranted recipient cannot receive a notification",
    },
    {
        "name": "durable_handoff_deduplication_bypass",
        "node": "test_cp03_outbox.CP03OutboxControlTests.test_C13_exact_replay_and_reconciliation_are_durable_and_deduplicated",
        "anchor": "disposition = \"RECONCILED\" if reconcile else \"REPLAY_SUPPRESSED\"",
        "mutant": "disposition = \"RECONCILED\" if reconcile else \"CREATED\"",
        "assertion": "C13 identical transition replay is durably suppressed, not recreated",
    },
    {
        "name": "worker_fencing_token_bypass",
        "node": "test_cp03_outbox.CP03OutboxControlTests.test_C20_claim_token_is_a_fencing_capability_not_a_plain_identifier",
        "anchor": "or attempt[\"lease_token_sha256\"] != expected_token_hash",
        "mutant": "or False and attempt[\"lease_token_sha256\"] != expected_token_hash",
        "assertion": "C20 a forged fencing token cannot complete a worker claim",
    },
    {
        "name": "deterministic_retry_backoff_bypass",
        "node": "test_cp03_outbox.CP03OutboxControlTests.test_C26_retry_schedule_is_versioned_deterministic_and_not_jittered",
        "anchor": "RETRY_BACKOFF_SECONDS = (5, 10, 20)",
        "mutant": "RETRY_BACKOFF_SECONDS = (6, 10, 20)",
        "assertion": "C26 first retry deadline is exactly the versioned five-second delay",
    },
    {
        "name": "receipt_scope_binding_bypass",
        "node": "test_cp03_outbox.CP03OutboxControlTests.test_C24_receipt_binds_exact_attempt_notification_destination_and_scope",
        "anchor": "row[\"destination_ref\"], _scope_hash(row[\"scope_json\"]), row[\"outcome\"],",
        "mutant": "row[\"destination_ref\"], \"0\" * 64, row[\"outcome\"],",
        "assertion": "C24 receipt scope digest must match the exact scoped notification attempt",
    },
    {
        "name": "r1_confirmation_evidence_identity_bypass",
        "node": "test_cp03_r1.CP03R1FiniteCorrectionTests.test_R1_01_missing_forged_foreign_early_and_conflicting_confirmation_is_refused",
        "anchor": "        if (any(evidence.get(key) != value for key, value in expected.items())\n                or row[\"schema_version\"] != DELIVERY_CONFIRMATION_SCHEMA_VERSION\n                or row[\"evidence_id\"] != expected_id):\n            raise HandoffIntegrityError(\"confirmation content differs from its durable attempt and receipt binding\")",
        "mutant": "        if False:\n            raise HandoffIntegrityError(\"confirmation content differs from its durable attempt and receipt binding\")",
        "assertion": "R1-01 forged content identity cannot produce DELIVERED",
    },
    {
        "name": "r1_source_derived_admission_bypass",
        "node": "test_cp03_r1.CP03R1FiniteCorrectionTests.test_R1_02_forged_audit_capability_is_rejected_before_handoff",
        "anchor": "if type(source_store) is not IncidentStore:",
        "mutant": "if False and type(source_store) is not IncidentStore:",
        "assertion": "R1-02 caller-supplied forged audit capability cannot enter source-derived handoff",
    },
    {
        "name": "r1_provider_result_lower_time_bound_bypass",
        "node": "test_cp03_r1.CP03R1FiniteCorrectionTests.test_R1_03_result_time_is_bounded_by_claim_dispatch_and_lease_fences",
        "anchor": "                        or timestamp < attempt[\"claimed_at\"]\n                        or attempt[\"dispatch_authorized_at\"] is None\n                        or timestamp < attempt[\"dispatch_authorized_at\"]",
        "mutant": "                        or attempt[\"dispatch_authorized_at\"] is None",
        "assertion": "R1-03 provider result cannot predate claim or dispatch authorization",
    },
    {
        "name": "r1_suppression_lease_generation_fence_bypass",
        "node": "test_cp03_r1.CP03R1FiniteCorrectionTests.test_R1_04_pre_dispatch_revocation_closes_fences_and_preserves_attempt_history",
        "anchor": "lease_generation=lease_generation+1,lease_owner=NULL,lease_until=NULL,current_attempt_id=NULL,\n                   next_attempt_at=NULL,last_outcome=? WHERE notification_id=?",
        "mutant": "lease_generation=lease_generation,lease_owner=NULL,lease_until=NULL,current_attempt_id=NULL,\n                   next_attempt_at=NULL,last_outcome=? WHERE notification_id=?",
        "assertion": "R1-04 revocation atomically increments the worker fencing generation",
    },
    {
        "name": "r1_recipient_read_grant_bypass",
        "node": "test_cp03_r1.CP03R1FiniteCorrectionTests.test_R1_05_recipient_reads_require_active_grant_scope_and_exact_recipient_binding",
        "anchor": "if not any(\"read_notifications\" in json.loads(row[\"permissions_json\"]) for row in rows):\n            raise RecipientError(\"recipient read authorization is unavailable\")",
        "mutant": "if False:\n            raise RecipientError(\"recipient read authorization is unavailable\")",
        "assertion": "R1-05 a separate active principal/recipient read grant is mandatory",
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
        "error_types": [node.attrib.get("type", "") for case in cases for node in case.findall("error")],
        "case_ids": [case.attrib.get("name", "") for case in cases],
        "bytes": path.stat().st_size,
        "sha256": _sha256(path.read_bytes()),
    }


def _run_node(*, python: str, evidence: Path, campaign: str, phase: str, node: str) -> dict:
    junit = evidence / f"{campaign}-{phase}.junit.xml"
    stdout_path = evidence / f"{campaign}-{phase}.stdout.txt"
    stderr_path = evidence / f"{campaign}-{phase}.stderr.txt"
    command = [
        python, str(RUNNER.relative_to(ROOT)), "--junit", str(junit),
        "--junit-suite", f"p7_alerts_notifications.cp03_mutation_{campaign}_{phase}",
        "--test", node,
    ]
    environment = os.environ.copy()
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    completed = subprocess.run(
        command, cwd=ROOT, env=environment,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    stdout_path.write_bytes(completed.stdout)
    stderr_path.write_bytes(completed.stderr)
    if not junit.is_file():
        raise RuntimeError(f"{campaign}/{phase}: test runner did not write JUnit")
    return {
        "command_argv": command,
        "command_shell_display": "PYTHONDONTWRITEBYTECODE=1 " + shlex.join(command),
        "process_exit_code": completed.returncode,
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
            or summary["error_types"] or not any(target_name in item for item in summary["case_ids"])):
        raise RuntimeError(f"{campaign['name']} did not cause one intended assertion-only failure: {result}")


def run(python: str, evidence: Path) -> dict:
    evidence.mkdir(parents=True, exist_ok=True)
    resolved = SOURCE.resolve()
    if not resolved.is_relative_to(ROOT.resolve()):
        raise RuntimeError("CP03 source escaped the active repository root")
    original = SOURCE.read_bytes()
    original_sha = _sha256(original)
    records = []
    for campaign in CAMPAIGNS:
        if SOURCE.read_bytes() != original:
            raise RuntimeError("CP03 source was not exactly restored before a campaign")
        baseline = _run_node(
            python=python, evidence=evidence, campaign=campaign["name"],
            phase="baseline", node=campaign["node"],
        )
        _expect_pass(baseline, campaign["name"] + " baseline")
        original_text = original.decode("utf-8", "strict")
        if original_text.count(campaign["anchor"]) != 1:
            raise RuntimeError(
                f"{campaign['name']}: mutation anchor count is {original_text.count(campaign['anchor'])}, expected one"
            )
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
            mutant_result = _run_node(
                python=python, evidence=evidence, campaign=campaign["name"],
                phase="mutant", node=campaign["node"],
            )
            _expect_assertion_failure(mutant_result, campaign)
        finally:
            SOURCE.write_bytes(original)
            restored = SOURCE.read_bytes()
            restore_sha = _sha256(restored)
            if restored != original or restore_sha != original_sha:
                raise RuntimeError(f"{campaign['name']}: original source bytes did not restore exactly")
        restored_result = _run_node(
            python=python, evidence=evidence, campaign=campaign["name"],
            phase="restored", node=campaign["node"],
        )
        _expect_pass(restored_result, campaign["name"] + " restored")
        records.append({
            "name": campaign["name"],
            "target_node": campaign["node"],
            "intended_assertion": campaign["assertion"],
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
        "schema": "p7-cp03-causal-mutation-report/1",
        "runtime_python_executable": python,
        "runtime_python_version": sys.version.split()[0],
        "source_path": str(SOURCE.relative_to(ROOT)),
        "source_sha256_after_all_restores": _sha256(SOURCE.read_bytes()),
        "campaign_count": len(records),
        "campaigns_passed": len(records),
        "campaigns": records,
        "overall_status": "PASS" if len(records) == len(CAMPAIGNS) else "FAIL",
    }
    report_path = evidence / "mutation-report.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"CP03_MUTATION_REPORT={report_path.relative_to(ROOT)}")
    print(f"CP03_MUTATION_CAMPAIGNS={len(records)}")
    print(f"CP03_MUTATION_PASSED={sum(item['status'].startswith('PASS') for item in records)}")
    print(f"CP03_SOURCE_SHA256_RESTORED={report['source_sha256_after_all_restores']}")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", default=sys.executable, help="bounded disposable qualification interpreter")
    parser.add_argument("--evidence", type=Path, default=DEFAULT_EVIDENCE,
                        help="CP03 mutation evidence directory")
    args = parser.parse_args(argv)
    evidence = args.evidence if args.evidence.is_absolute() else ROOT / args.evidence
    try:
        report = run(args.python, evidence)
    except Exception as exc:
        print(f"CP03_MUTATION_DRIVER_FAILURE={type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0 if report["overall_status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
