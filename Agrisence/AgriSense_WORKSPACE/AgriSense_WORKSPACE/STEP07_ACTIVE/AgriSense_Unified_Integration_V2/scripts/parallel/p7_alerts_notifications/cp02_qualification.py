"""Bounded Directive 06 CP02-R1 qualification and final complete-suite driver."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
RUNNER_REL = Path("scripts/parallel/p7_alerts_notifications/run_tests.py")
MUTATION_REL = Path("scripts/parallel/p7_alerts_notifications/cp02_mutation_probe.py")
DEFAULT_EVIDENCE = ROOT / "docs/M3/parallel/P7-alerts-notifications/evidence/CP02/R1/execution"
APPROVED_PYTHON = "/tmp/p7-r1-final-qualification/venv/bin/python"
FROZEN_FILES = (
    "scripts/parallel/p7_alerts_notifications/adapter.py",
    "scripts/parallel/p7_alerts_notifications/r1_seams.py",
    "scripts/parallel/p7_alerts_notifications/cp02_lifecycle.py",
    "scripts/parallel/p7_alerts_notifications/cp02_mutation_probe.py",
    "scripts/parallel/p7_alerts_notifications/cp02_qualification.py",
    "scripts/parallel/p7_alerts_notifications/cp02_manifest.py",
    "scripts/parallel/p7_alerts_notifications/run_tests.py",
    "tests/parallel/p7_alerts_notifications/test_adapter.py",
    "tests/parallel/p7_alerts_notifications/test_r1_seams.py",
    "tests/parallel/p7_alerts_notifications/test_cp02_lifecycle.py",
    "tests/parallel/p7_alerts_notifications/test_cp02_r1.py",
    "tests/parallel/p7_alerts_notifications/fixtures/cp02_source_inventory_v1.json",
    "tests/parallel/p7_alerts_notifications/fixtures/cp02_disease_inference_completed_v1.json",
)


def _display(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git_blob_sha1(data: bytes) -> str:
    return hashlib.sha1(f"blob {len(data)}\0".encode("ascii") + data).hexdigest()


def _identities() -> list[dict[str, str | int]]:
    records = []
    for relative in FROZEN_FILES:
        path = ROOT / relative
        data = path.read_bytes()
        records.append({
            "path": relative,
            "bytes": len(data),
            "sha256": _sha256(data),
            "git_blob_sha1": _git_blob_sha1(data),
        })
    return records


def _junit_summary(path: Path) -> dict:
    suite = ET.parse(path).getroot()
    cases = suite.findall("testcase")
    return {
        "suite_name": suite.attrib.get("name"),
        "tests": int(suite.attrib.get("tests", "0")),
        "failures": int(suite.attrib.get("failures", "0")),
        "errors": int(suite.attrib.get("errors", "0")),
        "skipped": int(suite.attrib.get("skipped", "0")),
        "node_ids": [f"{case.attrib.get('classname','')}.{case.attrib.get('name','')}" for case in cases],
        "sha256": _sha256(path.read_bytes()),
        "bytes": path.stat().st_size,
        "path": _display(path),
    }


def _probe_runtime(python: str, evidence: Path) -> dict:
    resolved = shutil.which(python) if not Path(python).is_file() else os.path.abspath(python)
    if not resolved:
        raise RuntimeError(f"cannot resolve requested Python executable: {python}")
    resolved = os.path.abspath(resolved)
    probe_code = (
        "import importlib.metadata, json, sys; "
        "print(json.dumps({'executable':sys.executable,'version':sys.version.split()[0],"
        "'rfc8785_version':importlib.metadata.version('rfc8785')}))"
    )
    command = [resolved, "-c", probe_code]
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    completed = subprocess.run(command, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, check=False)
    stdout_path = evidence / "runtime-probe.stdout.txt"
    stderr_path = evidence / "runtime-probe.stderr.txt"
    stdout_path.write_bytes(completed.stdout)
    stderr_path.write_bytes(completed.stderr)
    if completed.returncode != 0:
        raise RuntimeError(
            f"requested Python runtime probe failed with exit {completed.returncode}: "
            f"{completed.stderr.decode('utf-8', 'replace')}"
        )
    try:
        details = json.loads(completed.stdout.decode("utf-8").strip())
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError("requested Python runtime probe returned invalid JSON") from exc
    if os.path.abspath(details["executable"]) != resolved:
        raise RuntimeError(
            f"Python runtime executable mismatch: requested {resolved}, observed {details['executable']}"
        )
    if resolved != os.path.abspath(APPROVED_PYTHON):
        raise RuntimeError(f"unexpected Python executable {resolved!r}; required {APPROVED_PYTHON!r}")
    if details.get("version") != "3.11.2":
        raise RuntimeError(f"unexpected Python version {details.get('version')!r}; required '3.11.2'")
    if details.get("rfc8785_version") != "0.1.4":
        raise RuntimeError(f"unexpected rfc8785 version {details.get('rfc8785_version')!r}")
    return {
        "command_argv": command,
        "command_shell_display": "PYTHONDONTWRITEBYTECODE=1 " + shlex.join(command),
        "process_exit_code": completed.returncode,
        "stdout": {
            "path": _display(stdout_path),
            "bytes": len(completed.stdout),
            "sha256": _sha256(completed.stdout),
        },
        "stderr": {
            "path": _display(stderr_path),
            "bytes": len(completed.stderr),
            "sha256": _sha256(completed.stderr),
        },
        "details": details,
    }


def _run(command: list[str], *, evidence: Path, name: str) -> dict:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    completed = subprocess.run(command, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, check=False)
    stdout_path = evidence / f"{name}.stdout.txt"
    stderr_path = evidence / f"{name}.stderr.txt"
    stdout_path.write_bytes(completed.stdout)
    stderr_path.write_bytes(completed.stderr)
    return {
        "command_argv": command,
        "command_shell_display": "PYTHONDONTWRITEBYTECODE=1 " + shlex.join(command),
        "process_exit_code": completed.returncode,
        "stdout": {
            "path": _display(stdout_path),
            "bytes": len(completed.stdout),
            "sha256": _sha256(completed.stdout),
        },
        "stderr": {
            "path": _display(stderr_path),
            "bytes": len(completed.stderr),
            "sha256": _sha256(completed.stderr),
        },
    }


def _run_suite(*, python: str, evidence: Path, name: str, group: str,
               expected_nodes: int, suite_name: str) -> dict:
    junit = evidence / f"{name}.junit.xml"
    command = [
        python, str(RUNNER_REL), "--junit", str(junit),
        "--junit-suite", suite_name, "--group", group,
    ]
    result = _run(command, evidence=evidence, name=name)
    if not junit.is_file():
        raise RuntimeError(f"{name}: runner did not write JUnit")
    summary = _junit_summary(junit)
    result["junit"] = summary
    if (result["process_exit_code"] != 0 or summary["tests"] != expected_nodes
            or summary["failures"] != 0 or summary["errors"] != 0
            or summary["skipped"] != 0):
        raise RuntimeError(f"{name}: bounded suite gate failed: {result}")
    return result


def run(python: str, evidence: Path) -> dict:
    started_at = datetime.now(timezone.utc).isoformat()
    evidence.mkdir(parents=True, exist_ok=True)
    mutation_evidence = ROOT / "docs/M3/parallel/P7-alerts-notifications/evidence/CP02/R1/mutations"
    mutation_evidence.mkdir(parents=True, exist_ok=True)
    runtime_probe = _probe_runtime(python, evidence)
    runtime_details = runtime_probe["details"]
    python = runtime_details["executable"]
    rfc8785_version = runtime_details["rfc8785_version"]

    cp01 = _run_suite(
        python=python, evidence=evidence, name="cp01-preserved-45-regression",
        group="cp01_regression", expected_nodes=45,
        suite_name="p7_alerts_notifications.cp01_preserved_regression",
    )
    cp02 = _run_suite(
        python=python, evidence=evidence, name="cp02-c01-c20-controls",
        group="cp02_controls", expected_nodes=20,
        suite_name="p7_alerts_notifications.cp02_c01_c20_controls",
    )
    r1_controls = _run_suite(
        python=python, evidence=evidence, name="cp02-r1-finite-correction-controls",
        group="cp02_r1_corrections", expected_nodes=7,
        suite_name="p7_alerts_notifications.cp02_r1_finite_corrections",
    )

    mutation_command = [
        python, str(MUTATION_REL), "--python", python,
        "--evidence", str(mutation_evidence),
    ]
    mutations = _run(mutation_command, evidence=evidence, name="cp02-r1-eight-mutation-campaigns")
    mutation_report_path = mutation_evidence / "mutation-report.json"
    if not mutation_report_path.is_file():
        raise RuntimeError("mutation driver did not produce its structured R1 report")
    mutation_report = json.loads(mutation_report_path.read_text(encoding="utf-8"))
    mutations["report"] = {
        "path": _display(mutation_report_path),
        "bytes": mutation_report_path.stat().st_size,
        "sha256": _sha256(mutation_report_path.read_bytes()),
        "campaign_count": mutation_report.get("campaign_count"),
        "campaigns_passed": mutation_report.get("campaigns_passed"),
        "overall_status": mutation_report.get("overall_status"),
    }
    if (mutations["process_exit_code"] != 0 or mutation_report.get("campaign_count") != 8
            or mutation_report.get("campaigns_passed") != 8
            or mutation_report.get("overall_status") != "PASS"):
        raise RuntimeError(f"CP02-R1 causal mutation campaigns failed: {mutations}")
    lifecycle_source = ROOT / "scripts/parallel/p7_alerts_notifications/cp02_lifecycle.py"
    restored_sha = _sha256(lifecycle_source.read_bytes())
    if restored_sha != mutation_report.get("source_sha256_after_all_restores"):
        raise RuntimeError("mutation report and post-restore CP02 source SHA-256 disagree")

    frozen_before = _identities()
    frozen_path = evidence / "FROZEN_SOURCE_IDENTITIES_BEFORE_FINAL.txt"
    frozen_path.write_text(
        "P7_CP02_R1_SOURCE_FREEZE_BEFORE_HISTORICAL_AND_COMPLETE_SUITES\n"
        f"CAPTURED_AT_UTC={datetime.now(timezone.utc).isoformat()}\n"
        + json.dumps(frozen_before, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    historical_dedicated = _run_suite(
        python=python, evidence=evidence, name="cp02-preserved-historical-dedicated-65-suite",
        group="dedicated", expected_nodes=65,
        suite_name="p7_alerts_notifications.cp02_preserved_historical_dedicated",
    )
    complete = _run_suite(
        python=python, evidence=evidence, name="cp02-r1-final-complete-suite",
        group="complete", expected_nodes=72,
        suite_name="p7_alerts_notifications.cp02_r1_final_complete",
    )
    frozen_after = _identities()
    if frozen_before != frozen_after:
        raise RuntimeError("source identities changed during frozen historical/complete suite runs")
    frozen_after_path = evidence / "FROZEN_SOURCE_IDENTITIES_AFTER_FINAL.txt"
    frozen_after_path.write_text(
        "P7_CP02_R1_SOURCE_IDENTITY_READBACK_AFTER_FINAL_COMPLETE_SUITE\n"
        f"CAPTURED_AT_UTC={datetime.now(timezone.utc).isoformat()}\n"
        + json.dumps(frozen_after, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    summary = {
        "schema": "p7-cp02-r1-execution-summary/1",
        "checkpoint": "P7_CP02_R1_FINITE_CORRECTION",
        "directive": "Directive 06",
        "runtime_classification": "BOUNDED_P7_PURE_PYTHON_DEVELOPMENT",
        "python_executable": runtime_details["executable"],
        "python_version": runtime_details["version"],
        "runtime_probe": runtime_probe,
        "rfc8785_version": rfc8785_version,
        "rfc8785_wheel_sha256": "520d690b448ecf0703691c76e1a34a24ddcd4fc5bc41d589cb7c58ec651bcd48",
        "started_at_utc": started_at,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "cp01_preserved_45_regression": cp01,
        "cp02_c01_c20_controls": cp02,
        "cp02_r1_finite_correction_controls": r1_controls,
        "causal_mutation_campaigns": mutations,
        "preserved_historical_dedicated_suite": historical_dedicated,
        "final_complete_suite": complete,
        "frozen_source_identities": {
            "before": _display(frozen_path),
            "after": _display(frozen_after_path),
            "matched": True,
            "file_count": len(frozen_before),
            "identities": frozen_before,
        },
        "qualification_counts": {
            "cp01_nodes": cp01["junit"]["tests"],
            "cp02_nodes": cp02["junit"]["tests"],
            "r1_control_nodes": r1_controls["junit"]["tests"],
            "historical_dedicated_nodes": historical_dedicated["junit"]["tests"],
            "final_complete_nodes": complete["junit"]["tests"],
            "final_failures": complete["junit"]["failures"],
            "final_errors": complete["junit"]["errors"],
            "final_skipped": complete["junit"]["skipped"],
            "final_process_exit_code": complete["process_exit_code"],
        },
        "scope_limits": {
            "full_p7_t01_t13_control_pass_claimed": False,
            "canonical_runtime_qualified": False,
            "production_storage_qualified": False,
            "provider_delivery_or_cp03_outbox_implemented": False,
            "cp04_cp05_executed": False,
            "unrelated_broad_tests_run": False,
            "central_integration_or_physical_operation_performed": False,
            "official_p7_ref_advanced": False,
        },
        "overall_status": "PASS",
    }
    summary_path = evidence / "execution-summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"CP01_REGRESSION={cp01['junit']['tests']} PASS")
    print(f"CP02_C01_C20={cp02['junit']['tests']} PASS")
    print(f"CP02_R1_CONTROLS={r1_controls['junit']['tests']} PASS")
    print(f"MUTATIONS={mutation_report['campaigns_passed']}/8 PASS")
    print(f"HISTORICAL_DEDICATED={historical_dedicated['junit']['tests']} PASS")
    print(
        "FINAL_COMPLETE="
        f"{complete['junit']['tests']} tests, {complete['junit']['failures']} failures, "
        f"{complete['junit']['errors']} errors, {complete['junit']['skipped']} skipped, "
        f"exit={complete['process_exit_code']}"
    )
    print(f"EXECUTION_SUMMARY={_display(summary_path)}")
    return summary


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", default=sys.executable, help="exact bounded Python executable")
    parser.add_argument("--evidence", type=Path, default=DEFAULT_EVIDENCE,
                        help="CP02 execution evidence directory")
    args = parser.parse_args(argv)
    evidence = args.evidence if args.evidence.is_absolute() else ROOT / args.evidence
    try:
        summary = run(args.python, evidence)
    except Exception as exc:
        print(f"QUALIFICATION_FAILURE={type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0 if summary.get("overall_status") == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
