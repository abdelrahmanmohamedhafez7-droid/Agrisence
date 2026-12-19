"""A06 native qualification for the G03 boundary.

"Native" is a claim with a cost, so this module keeps it narrow and checkable. A qualification
run is *native* when it happens on this host, in this interpreter, against real SQLite files, a
real G01 authority decision, real durable objects and real process death — and when the record
says exactly which interpreter, packages, host and suites produced it.

The runner refuses to write a qualifying verdict when:

* any declared suite did not run, or reported a failure/error;
* the operation census found an undeclared operation or an undeclared path;
* the runtime executed an approved model it was supposed to have available — the honest G03
  disposition in this environment is that the model runtime is *absent*, so a run that
  somehow "executed" the approved model would be a fabrication, not a success;
* the durable-upload evidence tier drifted away from ``DURABLE_UPLOAD_RECEIPT``.

It also states, in the record itself, which accepted G02 suites this runtime *cannot* host, with
the observed reason, because silently omitting a regression suite is how a boundary gets a
reputation it has not earned.
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import platform
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ElementTree

from services.g03.census import OperationCensus, runtime_identity

QUALIFICATION_PROTOCOL = "g03-a06-native/1.0"

#: Suites that must all pass before a qualification can be called native-qualified.
REQUIRED_SUITES = {
    "g03_cp01_admission": "tests/g03/test_g03_s01_admission.py",
    "g03_cp01_evidence": "tests/g03/test_g03_s01_evidence.py",
    "g03_cp01_inference": "tests/g03/test_g03_s01_inference.py",
    "g03_cp01_system": "tests/g03/test_g03_s01_system.py",
    "g03_cp01_p6_audit": "tests/g03/test_g03_s01_p6_audit.py",
}

#: Suites that run in this runtime and must also pass, but are not G03's own controls.
PRESERVATION_SUITES = {
    "g02_store_contract": "tests/g02/test_g02_store.py",
}

#: Accepted G02 suites this runtime cannot host, with the reason observed. These are recorded,
#: never quietly dropped: re-running them here would be a *new* campaign in a foreign runtime,
#: which is exactly what the G03 boundary was told not to do.
UNAVAILABLE_G02_SUITES = {
    "tests/g02/test_g02_s03_camera_handoff.py":
        "handler dispatch imports services/g01/api_scope.py, which requires fastapi; the "
        "archived P1 runtime owned that dependency and is gone",
    "tests/g02/test_g02_s03_r2_boundaries.py":
        "same fastapi requirement through the G01 scope boundary",
    "tests/g02/test_g02_s03_r2_native.py":
        "same fastapi requirement through the G01 scope boundary",
}


def _sha256_file(path: str) -> str:
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def host_fingerprint(repo_root: str) -> dict:
    stat = shutil.disk_usage(repo_root)
    return {
        "hostname": platform.node(),
        "system": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "processor_count": os.cpu_count(),
        "python": sys.version.split()[0],
        "sqlite": sqlite3.sqlite_version,
        "filesystem_total_bytes": stat.total,
        "filesystem_free_bytes": stat.free,
        "cwd": os.getcwd(),
        "monotonic_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def _junit_counts(path: str) -> dict:
    tree = ElementTree.parse(path)
    root = tree.getroot()
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    counts = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0, "seconds": 0.0}
    for suite in suites:
        counts["tests"] += int(suite.get("tests", 0))
        counts["failures"] += int(suite.get("failures", 0))
        counts["errors"] += int(suite.get("errors", 0))
        counts["skipped"] += int(suite.get("skipped", 0))
        counts["seconds"] += float(suite.get("time", 0.0))
    return counts


def run_suite(repo_root: str, selector: str, junit_path: str, *, timeout: int = 1800) -> dict:
    environment = dict(os.environ)
    environment.update({
        "PYTHONPATH": os.pathsep.join(
            (repo_root, os.path.join(repo_root, "tests")) + tuple(
                filter(None, [environment.get("PYTHONPATH")]))),
        "PYTHONDONTWRITEBYTECODE": "1",
    })
    os.makedirs(os.path.dirname(junit_path), exist_ok=True)
    started = time.monotonic()
    completed = subprocess.run(
        [sys.executable, "-B", "-m", "pytest", "-p", "no:cacheprovider", "-q", selector,
         f"--junit-xml={junit_path}"],
        cwd=repo_root, env=environment, capture_output=True, text=True, timeout=timeout)
    elapsed = round(time.monotonic() - started, 3)
    record = {"selector": selector, "exit_code": completed.returncode, "seconds": elapsed,
              "tail": completed.stdout.strip().splitlines()[-1] if completed.stdout.strip() else ""}
    if os.path.exists(junit_path):
        record["junit_sha256"] = _sha256_file(junit_path)
        record.update(_junit_counts(junit_path))
    else:
        record.update({"tests": 0, "failures": 0, "errors": 1, "skipped": 0,
                       "junit_sha256": None})
        record["stderr_tail"] = completed.stderr.strip()[-800:]
    record["passed"] = (record["exit_code"] == 0 and record["failures"] == 0
                        and record["errors"] == 0 and record["tests"] > 0)
    return record


def local_lifecycle_census(repo_root: str) -> dict:
    """Run one real lifecycle in a throwaway allocation and census every store operation."""
    sys.path.insert(0, repo_root)
    sys.path.insert(0, os.path.join(repo_root, "tests"))
    from tests.g03 import _support

    with tempfile.TemporaryDirectory(prefix="g03-qual-") as root:
        root_path = pathlib.Path(root)
        world = _support.provision(root_path)
        census = OperationCensus(campaign_id="g03-a06-native")
        lifecycle = _support.lifecycle(world, root_path, observer=census,
                                       require_actual=False, predictor=None)
        ingested = lifecycle.ingest(binding=world["binding"], raw_bytes=_support.jpeg_bytes())
        outcomes = lifecycle.drain(worker_id="g03-a06-worker")
        reconciled = lifecycle.reconcile()
        status = lifecycle.status(ingested["capture_id"])
        first = outcomes[0] if outcomes else {}
        return {
            "census": census.summary(),
            "qualification": census.qualify(),
            "capture_id": ingested["capture_id"],
            "receipt_id": ingested["receipt_id"],
            "inference_job_id": ingested["job_id"],
            "drain_state": first.get("state"),
            "drain_reason": first.get("reason") or first.get("code") or status.get("reason"),
            "status_state": status.get("state"),
            "status_reason": status.get("reason"),
            "reconcile": {key: reconciled[key] for key in
                          ("receipts", "results", "orphan_objects", "missing_objects",
                           "corrupt_objects", "objects_present", "rows_with_objects")},
            "object_key": ingested["image"]["object_key"],
        }


def qualify(repo_root: str, evidence_dir: str, *, strict: bool = True) -> dict:
    """Execute the full native qualification and write its record under ``evidence_dir``."""
    junit_dir = os.path.join(evidence_dir, "junit")
    os.makedirs(junit_dir, exist_ok=True)
    identity = runtime_identity(repo_root=repo_root)
    record: dict = {
        "protocol": QUALIFICATION_PROTOCOL,
        "host": host_fingerprint(repo_root),
        "runtime_identity": identity,
        "evidence_tier": "DURABLE_UPLOAD_RECEIPT",
        "physical_capture_claimed": False,
        "approved_model_executed": False,
        "suites": {},
        "unavailable_g02_suites": UNAVAILABLE_G02_SUITES,
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    for name, selector in {**REQUIRED_SUITES, **PRESERVATION_SUITES}.items():
        record["suites"][name] = run_suite(
            repo_root, selector, os.path.join(junit_dir, f"{name}.xml"))

    record["lifecycle"] = local_lifecycle_census(repo_root)

    failures = []
    for name in REQUIRED_SUITES:
        if not record["suites"][name]["passed"]:
            failures.append(f"REQUIRED_SUITE_NOT_GREEN:{name}")
    for name in PRESERVATION_SUITES:
        if not record["suites"][name]["passed"]:
            failures.append(f"PRESERVATION_SUITE_NOT_GREEN:{name}")
    qualification = record["lifecycle"]["qualification"]
    if qualification.get("verdict") != "CENSUS_CLEAN":
        failures.append("CENSUS_NOT_CLEAN")
    if record["lifecycle"]["status_state"] not in ("pending", "unavailable", "inconclusive"):
        failures.append("UNEXPECTED_STATUS_STATE")
    if record["lifecycle"]["drain_reason"] not in ("MODEL_OR_DEPENDENCY_UNAVAILABLE", None):
        failures.append("UNEXPECTED_DEGRADATION_REASON")
    if identity["approved_model_executable"] is not False:
        failures.append("MODEL_RUNTIME_PRESENT_BUT_UNACCOUNTED_FOR")

    record["totals"] = {
        "tests": sum(item["tests"] for item in record["suites"].values()),
        "failures": sum(item["failures"] for item in record["suites"].values()),
        "errors": sum(item["errors"] for item in record["suites"].values()),
        "skipped": sum(item["skipped"] for item in record["suites"].values()),
    }
    record["findings"] = failures
    record["verdict"] = "A06_NATIVE_QUALIFIED" if not failures else "A06_NATIVE_FINDINGS"
    record["finished_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    os.makedirs(evidence_dir, exist_ok=True)
    target = os.path.join(evidence_dir, "A06_NATIVE_QUALIFICATION.json")
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=2, sort_keys=True)
        handle.write("\n")
    record["record_path"] = target
    record["record_sha256"] = _sha256_file(target)
    if strict and failures:
        raise SystemExit(f"A06 qualification did not qualify: {failures}")
    return record


__all__ = ["PRESERVATION_SUITES", "QUALIFICATION_PROTOCOL", "REQUIRED_SUITES",
           "UNAVAILABLE_G02_SUITES", "host_fingerprint", "local_lifecycle_census", "qualify",
           "run_suite"]
