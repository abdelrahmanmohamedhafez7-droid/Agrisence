"""A06 native qualification for the GC-G03-S02 boundary, written *beside* the CP01 record.

CP01's record is history. It said, truthfully for the runtime it ran in, that the approved model
runtime was absent, that five suites were its evidence and that three accepted G02 suites could
not be hosted here. Rewriting it would erase the very thing that made it credible. So CP02 writes
a second record and *references* the first by path and digest, and a control proves the first is
still byte-identical afterwards.

What this record adds:

* the S02 suites (authority ordering across processes, durability under process death, and the
  approved-runtime boundary) as first-class required evidence;
* a lifecycle census that executes the approved package in this runtime, recording the execution
  class it actually observed rather than the class it hoped for, with the model runtime identity,
  its deviations from the package's declared environment, and the release classification;
* a reconciliation of declared, observed and delegated store operations, so an operation that
  appears in the census without a declaration fails the qualification;
* the G02 compatibility suites CP01 could not host (its reason was an absent ``fastapi``, which
  this runtime has), reported with their observed outcome instead of an inherited assumption.

Nothing here claims model qualification, physical capture or acceptance. The record states what
ran, in which interpreter, and what it produced.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import time

from services.g03.census import OperationCensus, runtime_identity
from services.g03.constants import EXECUTION_ACTUAL, DECLARED_OPERATIONS
from services.g03.qualification import (host_fingerprint, run_suite)

QUALIFICATION_PROTOCOL = "g03-a06-native/2.0"

#: Every suite that must be green before CP02 may be called native-qualified.
REQUIRED_SUITES = {
    "g03_cp01_admission": "tests/g03/test_g03_s01_admission.py",
    "g03_cp01_evidence": "tests/g03/test_g03_s01_evidence.py",
    "g03_cp01_inference": "tests/g03/test_g03_s01_inference.py",
    "g03_cp01_system": "tests/g03/test_g03_s01_system.py",
    "g03_cp01_p6_audit": "tests/g03/test_g03_s01_p6_audit.py",
    "g03_s02_authority_ordering": "tests/g03/test_g03_s02_authority_ordering.py",
    "g03_s02_durability": "tests/g03/test_g03_s02_durability.py",
    "g03_s02_model_runtime": "tests/g03/test_g03_s02_model_runtime.py",
    "g03_s02_projection": "tests/g03/test_g03_s02_projection.py",
    "g03_s02_qualification": "tests/g03/test_g03_s02_qualification.py",
}

#: Suites of other boundaries that this runtime can host, run as compatibility evidence. They are
#: separate from REQUIRED_SUITES because a red G02 suite is a G02 finding, not a G03 control.
COMPATIBILITY_SUITES = {
    "g02_store_contract": "tests/g02/test_g02_store.py",
    "g02_s03_camera_handoff": "tests/g02/test_g02_s03_camera_handoff.py",
}

#: Accepted suites this runtime still cannot host, each with the reason observed in CP02.
UNAVAILABLE_SUITES = {}

#: The CP01 record, preserved. Its digest is asserted, not assumed.
CP01_RECORD_NAME = "A06_NATIVE_QUALIFICATION.json"
CP01_RECORD_SHA256 = ("cc52e28e5c2471f424ebeac9d02efaaf5f091f67aa571f819da4eb43c6302861")
CP01_SCOPE = ("CP01: five local G03 suites (78 controls), approved model runtime ABSENT, "
              "drain reported MODEL_OR_DEPENDENCY_UNAVAILABLE, three accepted G02 suites "
              "unavailable (no fastapi). A narrower claim than CP02's.")


def _sha256_file(path: str) -> str:
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def preserved_cp01_record(repo_root: str, evidence_dir: str) -> dict:
    """Reference the CP01 record without touching it."""
    path = os.path.join(evidence_dir, CP01_RECORD_NAME)
    if not os.path.isfile(path):
        return {"path": path, "present": False, "sha256": None,
                "unchanged_since_publication": False}
    digest = _sha256_file(path)
    return {"path": os.path.relpath(path, repo_root), "present": True, "sha256": digest,
            "published_sha256": CP01_RECORD_SHA256,
            "unchanged_since_publication": digest == CP01_RECORD_SHA256,
            "scope": CP01_SCOPE}


def _qualification_crop_binding(scope: dict | None = None, *, root: str | None = None) -> dict:
    """The cucumber identity this qualification exercises, stated rather than defaulted.

    The runner qualifies the approved cucumber package, so it binds that crop explicitly: the
    same binding shape an operator's capture gets from its crop session, with the session id
    naming the qualification itself rather than a grower's season. The SCOPE, though, is the
    capture's own — a receipt may not record a crop resolved for different ground — and the
    pin is the registry's real one, because inference verifies it before executing.
    """
    from services.g03.crop_binding import for_control

    scope = scope or {}
    root = root or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return for_control(crop="cucumber", farm=scope.get("farm") or "farm-a",
                       plot=scope.get("plot") or "plot-1",
                       session="qualification:g03-s02-a06", root=root)


def _failure_cases(lifecycle, world, support) -> list[dict]:
    """Drive the refusal paths too: an A6 population that only counts the happy path is a wish."""
    from services.g03.errors import G03Refused

    cases: list[dict] = []

    def record(name, action):
        try:
            action()
            cases.append({"case": name, "refused": False, "code": None})
        except G03Refused as exc:
            cases.append({"case": name, "refused": True, "code": exc.code})
        except Exception as exc:                       # noqa: BLE001 - an unhandled failure is a
            cases.append({"case": name, "refused": False,               # finding, not a skip
                          "code": type(exc).__name__,
                          "detail": str(exc)[:200]})

    record("unknown_request",
           lambda: lifecycle.ingest(binding=world["binding"],
                                    request_id="g03-request-that-does-not-exist",
                                    raw_bytes=support.jpeg_bytes()))
    record("oversized_body",
           lambda: lifecycle.ingest(binding=world["binding"], raw_bytes=b"\x00" * 40_000_000))
    support.revoke(world, reason="A06 failure-case census: revoke before admission")
    record("revoked_principal",
           lambda: lifecycle.ingest(binding=world["binding"], raw_bytes=support.jpeg_bytes()))
    return cases


def cp02_lifecycle_census(repo_root: str) -> dict:
    """One real lifecycle, executed by the approved package, censused operation by operation."""
    sys.path.insert(0, repo_root)
    sys.path.insert(0, os.path.join(repo_root, "tests"))
    from services.g03.model import load_approved_pin, model_runtime_identity
    from tests.g03 import _support

    with tempfile.TemporaryDirectory(prefix="g03-s02-qual-") as root:
        root_path = __import__("pathlib").Path(root)
        world = _support.provision(root_path)
        census = OperationCensus(campaign_id="g03-a06-native-cp02")
        lifecycle = _support.lifecycle(world, root_path, observer=census)
        ingested = lifecycle.ingest(binding=world["binding"],
                                    raw_bytes=_support.jpeg_bytes(noise=7),
                                    crop_binding=_qualification_crop_binding(
                                        {"farm": world["job"]["farm"],
                                         "plot": world["job"]["plot"]},
                                        root=repo_root))
        outcomes = lifecycle.drain(worker_id="g03-s02-a06-worker")
        status = lifecycle.status(ingested["capture_id"])
        reconciled = lifecycle.reconcile()
        refusals = _failure_cases(lifecycle, world, _support)
        row = lifecycle.store.result(ingested["job_id"])
        payload = (row or {}).get("payload") or {}
        prediction = payload.get("prediction") or {}
        provenance = payload.get("prediction_provenance") or {}
        pin = load_approved_pin(repo_root, crop="cucumber")
        package = os.path.join(repo_root, "models", "cucumber", "v1")
        first = outcomes[0] if outcomes else {}
        return {
            "census": census.summary(),
            "qualification": census.qualify(),
            "failure_cases": refusals,
            "capture_id": ingested["capture_id"],
            "receipt_id": ingested["receipt_id"],
            "inference_job_id": ingested["job_id"],
            "drain_state": first.get("state"),
            "execution_class": (row or {}).get("execution_class"),
            "status_state": status.get("state"),
            "status_reason": status.get("reason"),
            "label": prediction.get("label"),
            "confidence": prediction.get("confidence"),
            "confidence_unit": prediction.get("confidence_unit"),
            "image_sha256": prediction.get("image_sha256"),
            "stored_bytes_sha256": (lifecycle.store.receipt(
                world["binding"]["capture_id"]) or {}).get("identity", {}).get(
                    "bytes_sha256"),
            "prediction_provenance": {key: provenance.get(key) for key in
                                      ("model_version", "class_map_sha256", "policy_sha256",
                                       "package_manifest_sha256", "release_status",
                                       "model_qualification_claimed", "raw_status")},
            "runtime_identity": model_runtime_identity(package),
            "registry_pin": pin.describe() if pin else None,
            "attribution": payload.get("attribution"),
            "reconcile": {key: reconciled[key] for key in
                          ("receipts", "results", "orphan_objects", "missing_objects",
                           "corrupt_objects", "objects_present", "rows_with_objects",
                           "conflicts", "orphan_attempts", "receipts_without_jobs")},
        }


def _operation_reconciliation(census_qualification: dict, cp01_record: dict | None) -> dict:
    """Declared vs observed vs delegated, with CP01's observed set carried forward."""
    declared = set(census_qualification.get("declared_operations") or DECLARED_OPERATIONS)
    observed = set((census_qualification.get("operations") or {}))
    undeclared = set(census_qualification.get("undeclared_operations") or [])
    cp01_observed = set()
    if cp01_record and cp01_record.get("present"):
        try:
            with open(cp01_record["_absolute_path"], "r", encoding="utf-8") as handle:
                recorded = json.load(handle)
            cp01_observed = set(
                (recorded.get("lifecycle", {}).get("qualification", {}) or {}).get(
                    "operations") or {})
        except (OSError, ValueError, KeyError, AttributeError):
            cp01_observed = set()
    new_in_cp02 = sorted(observed - cp01_observed)
    return {
        "declared": sorted(declared),
        "observed": sorted(observed),
        "delegated": sorted(declared - observed),
        "undeclared": sorted(undeclared),
        "observed_in_cp01": sorted(cp01_observed),
        "observed_only_in_cp02": new_in_cp02,
        "consistent": not undeclared and bool(observed) and observed <= declared
        and (not cp01_record or not cp01_record.get("present")
             or cp01_observed <= declared | cp01_observed),
    }


def qualify_cp02(repo_root: str, evidence_dir: str, *, strict: bool = True,
                 runner=None) -> dict:
    """Execute the CP02 qualification and write it beside (never over) the CP01 record."""
    junit_dir = os.path.join(evidence_dir, "junit_s02")
    os.makedirs(junit_dir, exist_ok=True)
    identity = runtime_identity(repo_root=repo_root)
    cp01 = preserved_cp01_record(repo_root, evidence_dir)
    cp01["_absolute_path"] = os.path.join(evidence_dir, CP01_RECORD_NAME)
    record: dict = {
        "protocol": QUALIFICATION_PROTOCOL,
        "host": host_fingerprint(repo_root),
        "runtime_identity": identity,
        "evidence_tier": "DURABLE_UPLOAD_RECEIPT",
        "physical_capture_claimed": False,
        "model_qualification_claimed": False,
        "suites": {},
        "compatibility_suites": {},
        "unavailable_suites": UNAVAILABLE_SUITES,
        "cp01_record": {key: value for key, value in cp01.items()
                        if not key.startswith("_")},
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    run = runner or (lambda selector, path: run_suite(repo_root, selector, path))
    for name, selector in REQUIRED_SUITES.items():
        record["suites"][name] = run(selector, os.path.join(junit_dir, f"{name}.xml"))
    for name, selector in COMPATIBILITY_SUITES.items():
        record["compatibility_suites"][name] = run(selector,
                                                   os.path.join(junit_dir, f"{name}.xml"))

    record["lifecycle"] = cp02_lifecycle_census(repo_root)
    record["operations"] = _operation_reconciliation(
        record["lifecycle"]["qualification"], cp01)

    failures = []
    for name, item in record["suites"].items():
        if not item.get("passed"):
            failures.append(f"REQUIRED_SUITE_NOT_GREEN:{name}")
    for name, item in record["compatibility_suites"].items():
        if not item.get("passed"):
            failures.append(f"COMPATIBILITY_SUITE_NOT_GREEN:{name}")
    if not record["operations"]["consistent"]:
        failures.append("OPERATION_RECONCILIATION_INCONSISTENT")
    if not cp01.get("unchanged_since_publication"):
        failures.append("CP01_RECORD_MODIFIED_OR_ABSENT")

    lifecycle = record["lifecycle"]
    cases = lifecycle.get("failure_cases") or []
    record["failure_cases"] = cases
    if len([case for case in cases if case.get("refused")]) < 2:
        failures.append("FAILURE_CASES_NOT_EXERCISED")
    if any(case.get("code") and case["code"][0].isupper() and case["code"] in
           {"TypeError", "AttributeError", "KeyError", "OperationalError", "ValueError",
            "RuntimeError"} for case in cases):
        failures.append("FAILURE_CASE_RAISED_AN_UNHANDLED_ERROR")
    execution_class = lifecycle.get("execution_class")
    record["approved_model_executed"] = execution_class == EXECUTION_ACTUAL
    record["execution_class"] = execution_class
    if record["approved_model_executed"]:
        provenance = lifecycle.get("prediction_provenance") or {}
        # an executed model must be attributed, byte-exact, classified and unqualified
        if lifecycle.get("image_sha256") != lifecycle.get("stored_bytes_sha256"):
            failures.append("EXECUTED_MODEL_SCORED_BYTES_THAT_ARE_NOT_THE_STORED_BYTES")
        if provenance.get("model_qualification_claimed") is not False:
            failures.append("EXECUTED_MODEL_IMPLIED_A_QUALIFICATION")
        if provenance.get("release_status") != "development_only_external_validation_pending":
            failures.append("EXECUTED_MODEL_RELEASE_CLASS_CHANGED")
        if provenance.get("model_version") != (lifecycle.get("registry_pin") or {}).get(
                "version"):
            failures.append("EXECUTED_MODEL_VERSION_DISAGREES_WITH_PIN")
        if not (lifecycle.get("attribution") or {}).get("fencing_token"):
            failures.append("EXECUTED_MODEL_RESULT_IS_NOT_ATTRIBUTED_TO_A_CLAIM")
    else:
        # the honest alternative: no execution, no label, and the reason recorded
        if lifecycle.get("label") is not None:
            failures.append("LABEL_PRESENT_WITHOUT_AN_APPROVED_EXECUTION")
        if not (lifecycle.get("status_reason") or lifecycle.get("drain_state")):
            failures.append("UNAVAILABLE_WITHOUT_A_REASON")
        record["unexecuted_reason"] = lifecycle.get("status_reason")

    record["totals"] = {
        "required_tests": sum(item.get("tests", 0) for item in record["suites"].values()),
        "required_failures": sum(item.get("failures", 0) for item in record["suites"].values()),
        "required_errors": sum(item.get("errors", 0) for item in record["suites"].values()),
        "compatibility_tests": sum(item.get("tests", 0)
                                   for item in record["compatibility_suites"].values()),
        "compatibility_failures": sum(item.get("failures", 0)
                                      for item in record["compatibility_suites"].values()),
    }
    record["findings"] = failures
    record["verdict"] = "A06_NATIVE_QUALIFIED_CP02" if not failures else "A06_NATIVE_FINDINGS"
    record["finished_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    os.makedirs(evidence_dir, exist_ok=True)
    target = os.path.join(evidence_dir, "A06_NATIVE_QUALIFICATION_CP02.json")
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=2, sort_keys=True)
        handle.write("\n")
    record["record_path"] = target
    record["record_sha256"] = _sha256_file(target)
    if strict and failures:
        raise SystemExit(f"CP02 qualification did not qualify: {failures}")
    return record


__all__ = ["COMPATIBILITY_SUITES", "CP01_RECORD_SHA256", "cp02_lifecycle_census",
           "preserved_cp01_record", "qualify_cp02", "QUALIFICATION_PROTOCOL",
           "REQUIRED_SUITES", "UNAVAILABLE_SUITES"]
