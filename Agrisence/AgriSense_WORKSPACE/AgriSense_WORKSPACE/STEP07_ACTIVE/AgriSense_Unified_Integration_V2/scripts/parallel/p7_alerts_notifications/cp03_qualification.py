"""Bounded CP03 qualification: 32 controls, preserved 72-node regression, mutations, combined discovery."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
TEST_ROOT = ROOT / "tests/parallel/p7_alerts_notifications"
RUNNER = HERE / "run_tests.py"
MUTATION_DRIVER = HERE / "cp03_mutation_probe.py"
EVIDENCE = ROOT / "docs/M3/parallel/P7-alerts-notifications/evidence/CP03/R1/execution"
MUTATION_EVIDENCE = ROOT / "docs/M3/parallel/P7-alerts-notifications/evidence/CP03/R1/mutations"
APPROVED_RFC8785_WHEEL_SHA256 = "520d690b448ecf0703691c76e1a34a24ddcd4fc5bc41d589cb7c58ec651bcd48"
EXPECTED_RUNTIME = {"python": "3.11.2", "sqlite": "3.40.1", "rfc8785": "0.1.4"}
EXPECTED_MUTATION_CAMPAIGNS = 11
SOURCE_PATHS = (
    "scripts/parallel/p7_alerts_notifications/cp03_outbox.py",
    "scripts/parallel/p7_alerts_notifications/cp03_mutation_probe.py",
    "scripts/parallel/p7_alerts_notifications/cp03_qualification.py",
    "scripts/parallel/p7_alerts_notifications/run_tests.py",
    "tests/parallel/p7_alerts_notifications/test_cp03_outbox.py",
    "tests/parallel/p7_alerts_notifications/test_cp03_r1.py",
    "scripts/parallel/p7_alerts_notifications/cp02_lifecycle.py",
    "scripts/parallel/p7_alerts_notifications/r1_seams.py",
)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _path_hash(relative: str) -> dict:
    path = ROOT / relative
    data = path.read_bytes()
    return {"path": relative, "bytes": len(data), "sha256": _sha256(data)}


def _discovered_count(kind: str) -> int:
    for path in (str(ROOT), str(TEST_ROOT)):
        if path not in sys.path:
            sys.path.insert(0, path)
    if kind == "cp03_r1":
        suite = unittest.defaultTestLoader.loadTestsFromName("test_cp03_r1")
    elif kind == "complete":
        suite = unittest.defaultTestLoader.discover(
            start_dir=str(TEST_ROOT), pattern="test_*.py", top_level_dir=str(TEST_ROOT)
        )
    else:
        raise ValueError(f"unsupported dynamic test-discovery group: {kind}")
    return suite.countTestCases()


def _now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _runtime(python: str, env: dict[str, str]) -> dict:
    code = r'''import importlib.metadata,json,platform,sqlite3,ssl,sys,rfc8785
print(json.dumps({
 "python":sys.version.split()[0],"implementation":platform.python_implementation(),
 "platform":platform.platform(),"sqlite":sqlite3.sqlite_version,
 "openssl":ssl.OPENSSL_VERSION,"rfc8785":importlib.metadata.version("rfc8785"),
 "rfc8785_module":rfc8785.__file__,"python_executable":sys.executable
},sort_keys=True))'''
    completed = subprocess.run(
        [python, "-c", code], cwd=ROOT, env=env, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"bounded runtime probe failed: {completed.stderr}")
    result = json.loads(completed.stdout)
    observed = {"python": result["python"], "sqlite": result["sqlite"], "rfc8785": result["rfc8785"]}
    if observed != EXPECTED_RUNTIME:
        raise RuntimeError(f"runtime identity differs from the approved bounded runtime: {observed!r}")
    result.update({
        "approved_rfc8785_wheel_sha256": APPROVED_RFC8785_WHEEL_SHA256,
        "wheel_installation_note": "The exact approved wheel was hash-verified and installed offline into the private /tmp/p7-cp03-bounded/venv during preflight; no global installation or repository dependency change.",
        "bytecode_writes_disabled": env.get("PYTHONDONTWRITEBYTECODE") == "1",
    })
    if not result["bytecode_writes_disabled"]:
        raise RuntimeError("PYTHONDONTWRITEBYTECODE=1 is mandatory")
    return result


def _junit_summary(path: Path) -> dict:
    root = ET.parse(path).getroot()
    return {
        "tests": int(root.attrib.get("tests", "0")),
        "failures": int(root.attrib.get("failures", "0")),
        "errors": int(root.attrib.get("errors", "0")),
        "skipped": int(root.attrib.get("skipped", "0")),
        "sha256": _sha256(path.read_bytes()),
        "bytes": path.stat().st_size,
    }


def _run_suite(python: str, env: dict[str, str], *, name: str, group: str, expected: int) -> dict:
    junit = EVIDENCE / f"{name}.junit.xml"
    stdout_path = EVIDENCE / f"{name}.stdout.txt"
    stderr_path = EVIDENCE / f"{name}.stderr.txt"
    command = [
        python, str(RUNNER.relative_to(ROOT)), "--group", group,
        "--junit", str(junit), "--junit-suite", f"p7_alerts_notifications.cp03_{name}",
    ]
    completed = subprocess.run(
        command, cwd=ROOT, env=env, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, check=False, timeout=900,
    )
    stdout_path.write_bytes(completed.stdout)
    stderr_path.write_bytes(completed.stderr)
    if not junit.is_file():
        raise RuntimeError(f"{name}: runner did not write a JUnit record")
    summary = _junit_summary(junit)
    result = {
        "name": name,
        "group": group,
        "expected_tests": expected,
        "command_argv": command,
        "command_shell_display": "PYTHONDONTWRITEBYTECODE=1 " + shlex.join(command),
        "exit_code": completed.returncode,
        "stdout": {"path": str(stdout_path.relative_to(ROOT)),
                   "bytes": len(completed.stdout), "sha256": _sha256(completed.stdout)},
        "stderr": {"path": str(stderr_path.relative_to(ROOT)),
                   "bytes": len(completed.stderr), "sha256": _sha256(completed.stderr)},
        "junit_path": str(junit.relative_to(ROOT)),
        "junit": summary,
    }
    result["passed"] = (
        completed.returncode == 0 and summary["tests"] == expected
        and summary["failures"] == 0 and summary["errors"] == 0
        and summary["skipped"] == 0
    )
    return result


def _write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def run(python: str) -> dict:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    MUTATION_EVIDENCE.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    initial_sources = [_path_hash(path) for path in SOURCE_PATHS]
    runtime = _runtime(python, env)
    _write_json(EVIDENCE / "runtime_identity.json", {
        "schema": "p7-cp03-runtime-identity/1",
        "observed_at_utc": _now_utc(),
        **runtime,
    })
    results = []
    r1_expected = _discovered_count("cp03_r1")
    for name, group, expected in (
        ("cp03-r1-regression-cp03-controls-32", "cp03_controls", 32),
        ("cp03-r1-regression-cp01-cp02-preserved-72", "cp01_cp02_preserved", 72),
        ("cp03-r1-controls", "cp03_r1_controls", r1_expected),
    ):
        result = _run_suite(python, env, name=name, group=group, expected=expected)
        results.append(result)
        if not result["passed"]:
            report = {
                "schema": "p7-cp03-r1-qualification/1",
                "recorded_at_utc": _now_utc(),
                "status": "FAILED_BEFORE_MUTATION_OR_FINAL_COMBINED_GATE",
                "runtime": runtime,
                "r1_test_count_discovered_before_run": r1_expected,
                "source_hashes_before": initial_sources,
                "suite_results": results,
            }
            _write_json(EVIDENCE / "qualification.json", report)
            return report

    mutation_stdout = EVIDENCE / "cp03-r1-eleven-mutation-campaigns.stdout.txt"
    mutation_stderr = EVIDENCE / "cp03-r1-eleven-mutation-campaigns.stderr.txt"
    mutation_command = [python, str(MUTATION_DRIVER.relative_to(ROOT)), "--python", python,
                        "--evidence", str(MUTATION_EVIDENCE)]
    mutation_run = subprocess.run(
        mutation_command, cwd=ROOT, env=env, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, check=False, timeout=900,
    )
    mutation_stdout.write_bytes(mutation_run.stdout)
    mutation_stderr.write_bytes(mutation_run.stderr)
    mutation_report_path = MUTATION_EVIDENCE / "mutation-report.json"
    if not mutation_report_path.is_file():
        mutation_report = None
        mutation_sha = None
    else:
        mutation_report = json.loads(mutation_report_path.read_text(encoding="utf-8"))
        mutation_sha = _sha256(mutation_report_path.read_bytes())
    mutation_result = {
        "command_argv": mutation_command,
        "exit_code": mutation_run.returncode,
        "stdout": {"path": str(mutation_stdout.relative_to(ROOT)),
                   "bytes": len(mutation_run.stdout), "sha256": _sha256(mutation_run.stdout)},
        "stderr": {"path": str(mutation_stderr.relative_to(ROOT)),
                   "bytes": len(mutation_run.stderr), "sha256": _sha256(mutation_run.stderr)},
        "report_path": str(mutation_report_path.relative_to(ROOT)),
        "report_sha256": mutation_sha,
        "campaigns": mutation_report.get("campaign_count") if mutation_report else None,
        "passed": mutation_report.get("campaigns_passed") if mutation_report else None,
        "overall_status": mutation_report.get("overall_status") if mutation_report else None,
    }
    mutation_result["qualified"] = (
        mutation_run.returncode == 0
        and mutation_result["campaigns"] == EXPECTED_MUTATION_CAMPAIGNS
        and mutation_result["passed"] == EXPECTED_MUTATION_CAMPAIGNS
        and mutation_result["overall_status"] == "PASS"
    )
    if not mutation_result["qualified"]:
        report = {
            "schema": "p7-cp03-r1-qualification/1",
            "recorded_at_utc": _now_utc(),
            "status": "FAILED_CAUSAL_MUTATION_GATE",
            "runtime": runtime,
            "source_hashes_before": initial_sources,
            "suite_results": results,
            "mutation_result": mutation_result,
        }
        _write_json(EVIDENCE / "qualification.json", report)
        return report

    sources_after_mutation = [_path_hash(path) for path in SOURCE_PATHS]
    if sources_after_mutation != initial_sources:
        raise RuntimeError("CP03 sources or tests differ from the pre-mutation freeze after restore")

    combined_expected = _discovered_count("complete")
    combined = _run_suite(
        python, env, name="cp03-r1-combined-complete-discovery",
        group="complete", expected=combined_expected,
    )
    results.append(combined)
    sources_after_final = [_path_hash(path) for path in SOURCE_PATHS]
    source_identity_match = sources_after_final == initial_sources
    report = {
        "schema": "p7-cp03-r1-qualification/1",
        "recorded_at_utc": _now_utc(),
        "status": "CP03_R1_BOUNDED_SYNTHETIC_QUALIFICATION_PASS_PENDING_PUBLICATION_AND_INDEPENDENT_REVIEW"
        if combined["passed"] and source_identity_match else "FAILED_FINAL_COMBINED_OR_SOURCE_FREEZE_GATE",
        "runtime": runtime,
        "cp01_cp02_regression_freshly_executed": True,
        "cp03_historical_32_control_suite_freshly_executed": True,
        "r1_test_count_discovered_before_run": r1_expected,
        "complete_discovery_expected_count_derived_dynamically": combined_expected,
        "historical_cp02_results_reused_for_acceptance_record_only": False,
        "cp02_acceptance_record": "docs/M3/parallel/P7-alerts-notifications/evidence/CP02/INDEPENDENT_CENTRAL_ACCEPTANCE.json",
        "source_hashes_before": initial_sources,
        "source_hashes_after_mutation_restore": sources_after_mutation,
        "source_hashes_after_final_combined_run": sources_after_final,
        "source_identity_match": source_identity_match,
        "suite_results": results,
        "mutation_result": mutation_result,
        "scope_boundary": {
            "isolated_disposable_sqlite_only": True,
            "cross_database_atomicity_claimed": False,
            "exactly_once_provider_delivery_claimed": False,
            "external_provider_or_network_calls": False,
            "production_principal_or_recipient_authority": False,
            "production_worker_scheduler_or_route": False,
            "live_notification_or_physical_effect": False,
            "cp04_indicators_started": False,
            "independent_central_cp03_acceptance": "PENDING",
        },
    }
    _write_json(EVIDENCE / "source_freeze.json", {
        "schema": "p7-cp03-r1-source-freeze/1",
        "captured_before_qualification": initial_sources,
        "after_mutation_restore": sources_after_mutation,
        "after_final_combined_run": sources_after_final,
        "identical": source_identity_match,
    })
    _write_json(EVIDENCE / "qualification.json", report)
    print(f"CP03_R1_QUALIFICATION_STATUS={report['status']}")
    print(f"CP03_CONTROLS={results[0]['junit']['tests']}/{results[0]['expected_tests']} PASS")
    print(f"CP01_CP02_PRESERVED={results[1]['junit']['tests']}/{results[1]['expected_tests']} PASS")
    print(f"CP03_R1_CONTROLS={results[2]['junit']['tests']}/{results[2]['expected_tests']} PASS")
    print(f"CP03_R1_MUTATIONS={mutation_result['passed']}/{mutation_result['campaigns']} PASS")
    print(f"COMBINED_COMPLETE_DISCOVERY={combined['junit']['tests']}/{combined['expected_tests']} "
          f"FAILURES={combined['junit']['failures']} ERRORS={combined['junit']['errors']} "
          f"SKIPPED={combined['junit']['skipped']} EXIT={combined['exit_code']}")
    print(f"SOURCE_IDENTITY_MATCH={source_identity_match}")
    print(f"QUALIFICATION_RECORD={EVIDENCE / 'qualification.json'}")
    return report


def main(argv: list[str] | None = None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", default=sys.executable, help="approved private CP03 venv interpreter")
    args = parser.parse_args(argv)
    try:
        report = run(args.python)
    except Exception as exc:
        print(f"CP03_QUALIFICATION_FAILURE={type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0 if report.get("status") == "CP03_R1_BOUNDED_SYNTHETIC_QUALIFICATION_PASS_PENDING_PUBLICATION_AND_INDEPENDENT_REVIEW" else 1


if __name__ == "__main__":
    raise SystemExit(main())
